from __future__ import annotations

import argparse
import logging
from typing import Any, Protocol

from crawlit.config import Settings
from crawlit.db import SupabaseRepository
from crawlit.processing.enricher import extract_skills

logger = logging.getLogger(__name__)


class BackfillRepoLike(Protocol):
    def fetch_jobs_for_skill_backfill(self, limit: int = 5000) -> list[dict[str, Any]]: ...
    def update_job_skills(self, job_id: str, skills: list[str]) -> None: ...


def run_skill_backfill(
    repo: BackfillRepoLike,
    *,
    dry_run: bool = False,
    limit: int = 5000,
) -> dict[str, int]:
    """Re-extract skills for stored jobs and update changed rows without touching dedupe_hash."""
    rows = repo.fetch_jobs_for_skill_backfill(limit=limit)
    changed = 0
    updated = 0
    unchanged = 0

    for row in rows:
        old_skills = sorted({str(s) for s in (row.get("skills") or []) if s})
        new_skills = extract_skills(row.get("title") or "", row.get("description_text") or "")
        if new_skills == old_skills:
            unchanged += 1
            continue
        changed += 1
        if not dry_run:
            repo.update_job_skills(str(row["id"]), new_skills)
            updated += 1

    return {
        "scanned": len(rows),
        "changed": changed,
        "updated": updated,
        "unchanged": unchanged,
    }


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    parser = argparse.ArgumentParser(description="Backfill normalized skills for existing Supabase jobs.")
    parser.add_argument("--dry-run", action="store_true", help="Compute diffs without writing to Supabase")
    parser.add_argument("--limit", type=int, default=5000, help="Max jobs to scan (default: 5000)")
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    key = settings.supabase_service_role_key
    if args.dry_run and not key:
        key = settings.supabase_anon_key
    repo = SupabaseRepository(settings.supabase_url, key)
    stats = run_skill_backfill(repo, dry_run=args.dry_run, limit=args.limit)
    mode = "DRY-RUN" if args.dry_run else "APPLY"
    print(
        f"[{mode}] scanned={stats['scanned']} changed={stats['changed']} "
        f"updated={stats['updated']} unchanged={stats['unchanged']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
