from __future__ import annotations

import argparse
from pathlib import Path

from crawlit.config import Settings
from crawlit.db import SupabaseRepository
from crawlit.export_excel import export_jobs_to_excel


def main() -> int:
    parser = argparse.ArgumentParser(description="Export Can Tho IT jobs from Supabase to 4-sheet Excel.")
    parser.add_argument("--output", default="can_tho_it_jobs.xlsx", help="Output .xlsx file path")
    args = parser.parse_args()

    settings = Settings.from_env()
    repo = SupabaseRepository(settings.supabase_url, settings.supabase_anon_key or settings.supabase_service_role_key)
    df = repo.fetch_jobs_dataframe()
    content = export_jobs_to_excel(df, filters_summary={"Nguồn": "Tất cả (CLI)"})

    out_path = Path(args.output)
    out_path.write_bytes(content)
    print(f"Exported {len(df)} jobs to {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
