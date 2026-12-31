from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from crawlit.config import Settings
from crawlit.db import SupabaseRepository
from crawlit.export_excel import export_jobs_to_excel
from crawlit.processing.analytics import filter_jobs_by_month, month_bounds_utc


def build_export_bytes(
    full_df: pd.DataFrame,
    runs_df: pd.DataFrame,
    *,
    month: str | None = None,
    min_jobs: int = 3,
) -> tuple[bytes, int]:
    """Filter data for optional YYYY-MM month and build the 6-sheet Excel bytes."""
    if month:
        month_bounds_utc(month)
        view_df, _ = filter_jobs_by_month(full_df, month)
        summary = {"Nguồn": "Tất cả (CLI)", "Tháng báo cáo": month}
    else:
        view_df = full_df
        summary = {"Nguồn": "Tất cả (CLI)"}

    content = export_jobs_to_excel(
        view_df,
        filters_summary=summary,
        month=month,
        full_df=full_df,
        runs_df=runs_df,
        min_jobs=min_jobs,
    )
    return content, len(view_df)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export Can Tho IT jobs from Supabase to 6-sheet Excel.")
    parser.add_argument("--output", default="can_tho_it_jobs.xlsx", help="Output .xlsx file path")
    parser.add_argument("--month", default=None, help="Optional report month in YYYY-MM format")
    parser.add_argument("--min-jobs", type=int, default=3, help="Minimum jobs threshold for Skill Momentum (default: 3)")
    args = parser.parse_args(argv)

    if args.month:
        month_bounds_utc(args.month)

    settings = Settings.from_env()
    repo = SupabaseRepository(settings.supabase_url, settings.supabase_anon_key or settings.supabase_service_role_key)
    df = repo.fetch_jobs_dataframe()
    runs_df = repo.fetch_crawl_runs_dataframe(month=args.month)
    content, exported_count = build_export_bytes(df, runs_df, month=args.month, min_jobs=args.min_jobs)

    out_path = Path(args.output)
    out_path.write_bytes(content)
    print(f"Exported {exported_count} jobs to {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
