# Code Review Checklist

## Always check
- **Supabase reads/writes:** Queries over `jobs` or `crawl_runs` use `SupabaseRepository._fetch_paginated` (`src/crawlit/db.py`); write paths use `SUPABASE_SERVICE_ROLE_KEY`.
- **Regex safety:** New patterns in `SKILL_CATALOG` (`src/crawlit/processing/enricher.py`) have word/token boundaries and negative tests (URLs, substrings, Vietnamese false positives).
- **Dashboard & Excel parity:** Monthly metrics and Skill Momentum reuse `src/crawlit/processing/analytics.py`; changes to sheets or CLI flags stay synced with `README.md` and `AGENTS.md`.
- **Dedupe compatibility:** `compute_dedupe_hash` normalization (`src/crawlit/processing/dedupe.py`) stays backward-compatible.
