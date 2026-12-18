from __future__ import annotations

import logging
from typing import Protocol

from crawlit.models import CrawlRunResult, NormalizedJob, RawJob
from crawlit.processing.enricher import enrich_job
from crawlit.processing.filter_it import evaluate_job_relevance
from crawlit.processing.salary import parse_salary

logger = logging.getLogger(__name__)


class ScraperLike(Protocol):
    source_name: str

    def fetch_jobs(self, max_pages: int = 5) -> list[RawJob]: ...


class RepoLike(Protocol):
    def start_run(self, source: str) -> str: ...
    def finish_run(self, run_id: str, result: CrawlRunResult) -> None: ...
    def upsert_raw_jobs(self, run_id: str, jobs: list[RawJob]) -> None: ...
    def upsert_normalized_jobs(self, jobs: list[NormalizedJob]) -> tuple[int, int]: ...
    def mark_stale_jobs_inactive(self, stale_days: int) -> int: ...


def run_crawl_pipeline(
    scrapers: list[ScraperLike],
    repo: RepoLike,
    stale_days: int = 7,
    max_pages: int = 5,
    usd_to_vnd: int = 25_000,
) -> list[CrawlRunResult]:
    """Run all scrapers with per-source fault isolation and persist results."""
    results: list[CrawlRunResult] = []
    for scraper in scrapers:
        run_id = repo.start_run(scraper.source_name)
        try:
            raw_jobs = scraper.fetch_jobs(max_pages=max_pages)
            repo.upsert_raw_jobs(run_id, raw_jobs)

            normalized_by_hash: dict[str, NormalizedJob] = {}
            for raw in raw_jobs:
                decision = evaluate_job_relevance(raw)
                if not decision.is_valid:
                    continue
                salary = parse_salary(raw.salary_raw, usd_to_vnd=usd_to_vnd)
                norm = enrich_job(raw, decision, salary)
                if norm.dedupe_hash in normalized_by_hash:
                    normalized_by_hash[norm.dedupe_hash].source_urls.update(norm.source_urls)
                else:
                    normalized_by_hash[norm.dedupe_hash] = norm

            new_count, updated_count = repo.upsert_normalized_jobs(list(normalized_by_hash.values()))
            res = CrawlRunResult(
                source=scraper.source_name,
                status="success",
                jobs_fetched=len(raw_jobs),
                jobs_new=new_count,
                jobs_updated=updated_count,
            )
        except Exception as exc:
            logger.exception("Scraper %s failed", scraper.source_name)
            res = CrawlRunResult(
                source=scraper.source_name,
                status="failed",
                error_message=str(exc),
            )
        repo.finish_run(run_id, res)
        results.append(res)

    repo.mark_stale_jobs_inactive(stale_days)
    return results
