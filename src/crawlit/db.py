from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import pandas as pd
from supabase import Client, create_client

from crawlit.models import CrawlRunResult, NormalizedJob, RawJob
from crawlit.processing.analytics import month_bounds_utc


class SupabaseRepository:
    """Repository wrapping Supabase PostgREST operations."""

    def __init__(self, url: str, key: str) -> None:
        if not url or not key:
            raise ValueError("SUPABASE_URL and Supabase key must be provided")
        self.client: Client = create_client(url, key)

    def start_run(self, source: str) -> str:
        res = (
            self.client.table("crawl_runs")
            .insert({"source": source, "status": "running"})
            .execute()
        )
        return str(res.data[0]["id"])

    def finish_run(self, run_id: str, result: CrawlRunResult) -> None:
        (
            self.client.table("crawl_runs")
            .update(
                {
                    "status": result.status,
                    "finished_at": datetime.now(timezone.utc).isoformat(),
                    "jobs_fetched": result.jobs_fetched,
                    "jobs_new": result.jobs_new,
                    "jobs_updated": result.jobs_updated,
                    "error_message": result.error_message,
                }
            )
            .eq("id", run_id)
            .execute()
        )

    def upsert_raw_jobs(self, run_id: str, jobs: list[RawJob]) -> None:
        if not jobs:
            return
        now_iso = datetime.now(timezone.utc).isoformat()
        deduped: dict[tuple[str, str], dict[str, Any]] = {}
        for j in jobs:
            deduped[(j.source, j.source_job_id)] = {
                "run_id": run_id,
                "source": j.source,
                "source_job_id": j.source_job_id,
                "job_url": j.job_url,
                "raw_payload": j.raw_payload,
                "crawled_at": now_iso,
            }
        self.client.table("raw_jobs").upsert(list(deduped.values()), on_conflict="source,source_job_id").execute()

    def upsert_normalized_jobs(self, jobs: list[NormalizedJob]) -> tuple[int, int]:
        if not jobs:
            return 0, 0
        deduped_jobs: dict[str, NormalizedJob] = {}
        for job in jobs:
            if job.dedupe_hash in deduped_jobs:
                deduped_jobs[job.dedupe_hash].source_urls.update(job.source_urls)
            else:
                deduped_jobs[job.dedupe_hash] = job.model_copy(deep=True)
        unique_jobs = list(deduped_jobs.values())
        hashes = [j.dedupe_hash for j in unique_jobs]
        existing_res = (
            self.client.table("jobs")
            .select("dedupe_hash, first_seen_at, source_urls")
            .in_("dedupe_hash", hashes)
            .execute()
        )
        existing_map: dict[str, dict[str, Any]] = {
            row["dedupe_hash"]: row for row in (existing_res.data or [])
        }

        now_iso = datetime.now(timezone.utc).isoformat()
        new_count = 0
        updated_count = 0
        rows_to_upsert: list[dict[str, Any]] = []

        for job in unique_jobs:
            payload = job.model_dump(mode="json")
            if job.dedupe_hash in existing_map:
                prev = existing_map[job.dedupe_hash]
                merged_urls = dict(prev.get("source_urls") or {})
                merged_urls.update(job.source_urls)
                payload["first_seen_at"] = prev["first_seen_at"]
                payload["source_urls"] = merged_urls
                updated_count += 1
            else:
                payload["first_seen_at"] = now_iso
                new_count += 1

            payload["last_seen_at"] = now_iso
            payload["is_active"] = True
            rows_to_upsert.append(payload)

        self.client.table("jobs").upsert(rows_to_upsert, on_conflict="dedupe_hash").execute()
        return new_count, updated_count

    def mark_stale_jobs_inactive(self, stale_days: int = 7) -> int:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=stale_days)).isoformat()
        res = (
            self.client.table("jobs")
            .update({"is_active": False})
            .eq("is_active", True)
            .lt("last_seen_at", cutoff)
            .execute()
        )
        return len(res.data or [])

    def _fetch_paginated(
        self,
        table: str,
        select_cols: str,
        order_col: str,
        *,
        limit: int = 5000,
        page_size: int = 1000,
        gte_col: str | None = None,
        gte_val: str | None = None,
        lt_col: str | None = None,
        lt_val: str | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch up to `limit` rows in `page_size` batches to bypass PostgREST 1,000-row caps."""
        if limit <= 0:
            return []
        rows: list[dict[str, Any]] = []
        offset = 0
        while len(rows) < limit:
            batch_size = min(page_size, limit - len(rows))
            query = self.client.table(table).select(select_cols)
            if gte_col and gte_val is not None:
                query = query.gte(gte_col, gte_val)
            if lt_col and lt_val is not None:
                query = query.lt(lt_col, lt_val)
            res = (
                query.order(order_col, desc=True)
                .order("id", desc=True)
                .range(offset, offset + batch_size - 1)
                .execute()
            )
            batch = list(res.data or [])
            rows.extend(batch)
            if len(batch) < batch_size:
                break
            offset += len(batch)
        return rows[:limit]

    def fetch_jobs_dataframe(self, limit: int = 5000) -> pd.DataFrame:
        rows = self._fetch_paginated("jobs", "*", "last_seen_at", limit=limit)
        return pd.DataFrame(rows)

    def fetch_jobs_for_skill_backfill(self, limit: int = 5000) -> list[dict[str, Any]]:
        """Fetch job id, title, description_text, and current skills for re-enrichment."""
        return self._fetch_paginated(
            "jobs",
            "id, title, description_text, skills",
            "last_seen_at",
            limit=limit,
        )

    def update_job_skills(self, job_id: str, skills: list[str]) -> None:
        """Update only the skills column for a job row, preserving dedupe_hash."""
        (
            self.client.table("jobs")
            .update({"skills": skills})
            .eq("id", job_id)
            .execute()
        )

    def fetch_crawl_runs_dataframe(
        self,
        month: str | None = None,
        limit: int = 5000,
    ) -> pd.DataFrame:
        """Fetch crawl_runs logs, optionally filtered to a YYYY-MM UTC month."""
        gte_val: str | None = None
        lt_val: str | None = None
        if month:
            start_dt, end_dt = month_bounds_utc(month)
            gte_val = start_dt.isoformat()
            lt_val = end_dt.isoformat()
        rows = self._fetch_paginated(
            "crawl_runs",
            "id, source, started_at, finished_at, status, jobs_fetched, jobs_new, jobs_updated, error_message",
            "started_at",
            limit=limit,
            gte_col="started_at" if month else None,
            gte_val=gte_val,
            lt_col="started_at" if month else None,
            lt_val=lt_val,
        )
        return pd.DataFrame(rows)
