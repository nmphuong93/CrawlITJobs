from __future__ import annotations

import argparse
import logging
import sys

from crawlit.config import Settings
from crawlit.db import SupabaseRepository
from crawlit.pipeline import run_crawl_pipeline
from crawlit.scrapers import get_scrapers


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    parser = argparse.ArgumentParser(description="Crawl Can Tho IT jobs and upsert to Supabase.")
    parser.add_argument("--sources", default="all", help="Comma-separated source names or 'all'")
    parser.add_argument("--max-pages", type=int, default=5, help="Max pages per source")
    args = parser.parse_args()

    settings = Settings.from_env()
    repo = SupabaseRepository(settings.supabase_url, settings.supabase_service_role_key)
    selected = None if args.sources.strip().lower() == "all" else [s.strip() for s in args.sources.split(",") if s.strip()]
    scrapers = get_scrapers(selected, settings=settings)

    results = run_crawl_pipeline(
        scrapers=scrapers,
        repo=repo,
        stale_days=settings.stale_days,
        max_pages=args.max_pages,
        usd_to_vnd=settings.usd_to_vnd,
    )
    for r in results:
        print(f"[{r.source}] status={r.status} fetched={r.jobs_fetched} new={r.jobs_new} updated={r.jobs_updated}")
        if r.error_message:
            print(f"  error={r.error_message}", file=sys.stderr)

    return 1 if all(r.status == "failed" for r in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
