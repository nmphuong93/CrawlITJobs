<!-- Verified 2026-12-31 against 35de16d. -->

# CrawlITJobs

Hệ thống thu thập, chuẩn hóa, khử trùng lặp và phân tích dữ liệu tuyển dụng IT tại TP. Cần Thơ. Python >=3.11 (`src/crawlit/`), Supabase (PostgreSQL), Streamlit + Plotly (`app/dashboard.py`), Excel 6 sheet (`openpyxl`), Scrapling + `httpx`. Tài liệu kế hoạch BMad lưu trong `_bmad-output/`.

## Policy

- Never push directly to `main`; always create a feature branch and open a PR.
- Never commit `.env`, API keys, or proxy credentials (`TOPCV_PROXY`, `TOPDEV_PROXY`).
- Never commit generated `.xlsx` export files (e.g., `can_tho_it_jobs.xlsx`).
- Write operations to `crawl_runs`, `raw_jobs`, and `jobs` must use `SUPABASE_SERVICE_ROLE_KEY`; Supabase RLS restricts `anon`/`authenticated` to `SELECT` on `jobs` and `crawl_runs` only (`raw_jobs` has no anon policy).

## Where things are

- Reviewing code before opening a PR: follow `REVIEW.md`.
- Configuring environment variables or proxy/stealth flags: see `.env.example` and `src/crawlit/config.py`.
- Adding or modifying scrapers: `src/crawlit/scrapers/` and `SCRAPER_REGISTRY` in `src/crawlit/scrapers/__init__.py`.
- Editing IT filtering, salary normalization, enrichment, or dedupe: `src/crawlit/processing/`.
- Changing pipeline orchestration or CLI entry points: `src/crawlit/pipeline.py`, `scripts/run_crawl.py`, `scripts/run_export.py`, `scripts/backfill_skills.py`.
- Modifying database schema, views, or RLS policies: `supabase/migrations/001_init_schema.sql`.
- Updating Dashboard UI or 6-sheet Excel export: `app/dashboard.py` and `src/crawlit/export_excel.py`.
- Inspecting CI schedules or release builds: `.github/workflows/crawl.yml` and `.github/workflows/release.yml`.
- Reviewing prior architecture/design decisions: `docs/superpowers/specs/` and `docs/superpowers/plans/`.

## Running and verifying

- Python `>=3.11` required (CI uses `3.11`).
- Run tests via `.venv/bin/pytest -q` (uses offline fixtures in `tests/fixtures/`, no network or Supabase calls).
- Run crawl locally: `.venv/bin/python scripts/run_crawl.py --sources all --max-pages 3`.
- Export Excel locally: `.venv/bin/python scripts/run_export.py --output can_tho_it_jobs.xlsx` (add `--month YYYY-MM` for a monthly report).
- Dry-run skill backfill locally: `.venv/bin/python scripts/backfill_skills.py --dry-run`.
- Run Dashboard locally: `.venv/bin/streamlit run app/dashboard.py`.
- First-time Scrapling stealth setup on a fresh environment requires `scrapling install`.

## Conventions that differ from defaults

- Cross-board deduplication relies on `compute_dedupe_hash(company, title, work_mode)` (`src/crawlit/processing/dedupe.py`); keep title/company normalization backward-compatible to avoid duplicate `jobs` rows.
- `run_crawl_pipeline` (`src/crawlit/pipeline.py`) isolates failures per source; `scripts/run_crawl.py` exits `1` only when every selected source fails.
- All monetary metrics normalize to monthly VND (`USD_TO_VND=25000` default in `Settings`).

## Known pitfalls

- `topcv.vn` and `topdev.vn` block datacenter IPs (e.g., GitHub Actions) and hold long-lived tracking connections: keep `"network_idle": False` in Scrapling `StealthyFetcher` calls (`src/crawlit/scrapers/topcv.py`, `src/crawlit/scrapers/topdev.py`) to avoid 60s hangs, and use `TOPCV_PROXY`/`TOPDEV_PROXY` with `*_STEALTHY=1` when needed.
- Supabase PostgREST caps single responses at 1,000 rows regardless of `.limit()`; route bulk reads through `SupabaseRepository._fetch_paginated` (`src/crawlit/db.py`) with secondary `.order("id", desc=True)`.
- Guard missing pandas columns with explicit `index=df.index` and `dtype="datetime64[ns, UTC]"` for timestamps (avoid tz-naive `NaT` vs UTC comparisons), and always pass `regex=False` to user-entered `.str.contains()` filters.
