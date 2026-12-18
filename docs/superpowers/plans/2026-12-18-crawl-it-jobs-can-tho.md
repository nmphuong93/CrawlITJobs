# Crawl IT Jobs Cần Thơ Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build an automated Python pipeline running on GitHub Actions to crawl, filter, enrich, and deduplicate Cần Thơ IT job postings into Supabase, paired with a Streamlit Community Cloud dashboard and 4-sheet Excel exporter.

**Architecture:** Each job board is implemented as an isolated adapter inheriting from `BaseScraper` so one source failing never halts the run. Raw payloads pass through pure-Python processing modules (IT/location filter, Vietnamese salary parser, role/level/skills enricher, dedupe hasher) before upserting into Supabase PostgreSQL. A Streamlit + Plotly dashboard reads from Supabase via `SUPABASE_ANON_KEY` and feeds the exact filtered DataFrame into an `openpyxl` 4-sheet Excel exporter.

**Tech Stack:** Python 3.11+, httpx, BeautifulSoup4, selectolax, Pydantic v2, supabase-py, pandas, openpyxl, Streamlit, Plotly, pytest, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-18-crawl-it-jobs-can-tho-design.md`

## Global Constraints

- Python >= 3.11; all secrets (`SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_ANON_KEY`) must be loaded from environment variables or `.env`, never hardcoded.
- HTTP scrapers must enforce 1–3s polite delay between requests and exponential backoff on HTTP 429/5xx; failure of one source must be logged to `crawl_runs` without aborting other sources.
- `work_mode` must strictly be one of `"onsite"`, `"hybrid"`, `"remote"`; all normalized salaries (`salary_min_vnd`, `salary_max_vnd`) are integer VND per month.
- Excel exports must always contain all 4 sheets (`Tong_Quan`, `Danh_Sach_Viec_Lam`, `Thong_Ke_Ky_Nang`, `Thong_Ke_Cong_Ty`) even when 0 rows match.

## Review Focus

- **Non-IT spam & false "Toàn quốc" Cần Thơ tags:** Sales/accounting jobs mentioning "phần mềm" or nationwide posts whose actual workplace is HCM/HN must be rejected unless `work_mode == "remote"` — pinned in Task 2 (`test_rejects_non_it_and_non_cantho_workplace`).
- **Vietnamese salary format edge cases:** Ranges like `"15 - 20 triệu"`, `"Tới 25 triệu"`, `"1,000 - 1,500 USD"`, and `"Thỏa thuận"` must normalize cleanly to integer VND/month or `is_negotiable=True` — pinned in Task 3 (`test_parse_salary_vietnamese_variants`).
- **Isolated source failures in GitHub Actions:** HTTP 403/429 or HTML layout changes in one scraper must record `status="failed"` in `crawl_runs` and still complete remaining sources — pinned in Task 6 (`test_pipeline_isolates_failing_source`).
- **Cross-board & multi-day deduplication:** Same job posted across TopCV and vieclamcantho or crawled over multiple days must upsert a single `jobs` row, preserve `first_seen_at`, update `last_seen_at`, and merge `source_urls` — pinned in Task 4 & Task 6 (`test_dedupe_hash_and_merge_source_urls`).
- **Empty database or zero-row filter state:** Streamlit dashboard and Excel exporter must render/export cleanly without raising `KeyError` or `ZeroDivisionError` when 0 rows exist — pinned in Task 7 & Task 8 (`test_export_empty_dataframe_produces_valid_4_sheets`, `test_dashboard_empty_state_renders`).

---

## File Structure

- `pyproject.toml`, `requirements.txt`, `.env.example`: Package metadata, dependencies, and environment template.
- `supabase/migrations/001_init_schema.sql`: Tables (`crawl_runs`, `raw_jobs`, `jobs`), indexes, views (`v_jobs_summary`, `v_skill_stats`, `v_company_stats`), and RLS policies.
- `src/crawlit/config.py`: `Settings` loader from environment.
- `src/crawlit/models.py`: Pydantic v2 models (`RawJob`, `NormalizedJob`, `CrawlRunResult`).
- `src/crawlit/processing/filter_it.py`: IT relevance check, Cần Thơ district extraction, and `work_mode` classifier.
- `src/crawlit/processing/salary.py`: Vietnamese/USD salary string parser to monthly VND.
- `src/crawlit/processing/enricher.py`: `role_category`, `level`, `skills`, and `exp_years_min` extractor.
- `src/crawlit/processing/dedupe.py`: Text normalizer and `compute_dedupe_hash`.
- `src/crawlit/scrapers/base.py`: `BaseScraper` with `httpx.Client`, polite delay, and retry backoff.
- `src/crawlit/scrapers/{vieclamcantho,topcv,careerviet,vietnamworks}.py`: 4 MVP source adapters.
- `src/crawlit/db.py`: `SupabaseRepository` for `crawl_runs`, `raw_jobs`, `jobs` upsert/merge, expiry marking, and dashboard queries.
- `src/crawlit/pipeline.py`: `run_crawl_pipeline` orchestrating isolated source execution.
- `src/crawlit/export_excel.py`: `export_jobs_to_excel` producing the 4-sheet formatted `.xlsx`.
- `app/dashboard.py`: Streamlit + Plotly dashboard with filters, 6 metric/chart blocks, job table, and Excel download button.
- `scripts/run_crawl.py`, `scripts/run_export.py`: CLI entrypoints for GitHub Actions and local runs.
- `.github/workflows/crawl.yml`: Daily cron + manual `workflow_dispatch` workflow.
- `tests/fixtures/*.html|json` & `tests/test_*.py`: Unit and offline fixture tests.

---

### Task 1: Project Scaffolding, Pydantic Models & Supabase Migration

**Files:**
- Create: `pyproject.toml`, `requirements.txt`, `.env.example`, `.gitignore`
- Create: `supabase/migrations/001_init_schema.sql`
- Create: `src/crawlit/__init__.py`, `src/crawlit/config.py`, `src/crawlit/models.py`
- Test: `tests/test_models.py`

**Interfaces:**
- Produces:
  - `Settings` (`src/crawlit/config.py`): `from_env() -> Settings` with `supabase_url`, `supabase_service_role_key`, `supabase_anon_key`, `request_delay_min: float = 1.0`, `request_delay_max: float = 3.0`, `stale_days: int = 7`.
  - `RawJob` (`src/crawlit/models.py`): `source`, `source_job_id`, `job_url`, `title`, `company_name`, `location_raw`, `salary_raw`, `description_text`, `posted_at: date | None`, `deadline_at: date | None`, `raw_payload: dict`.
  - `NormalizedJob` (`src/crawlit/models.py`): `dedupe_hash`, `title`, `title_norm`, `company_name`, `company_norm`, `district: str | None`, `location_raw`, `work_mode: Literal["onsite", "hybrid", "remote"]`, `role_category`, `level`, `skills: list[str]`, `exp_years_min: float | None`, `salary_raw`, `salary_min_vnd: int | None`, `salary_max_vnd: int | None`, `is_negotiable: bool`, `primary_source`, `source_urls: dict[str, str]`, `description_text`, `posted_at: date | None`, `deadline_at: date | None`.
  - `CrawlRunResult` (`src/crawlit/models.py`): `source`, `status: Literal["success", "failed"]`, `jobs_fetched: int`, `jobs_new: int`, `jobs_updated: int`, `error_message: str | None`.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_models.py
from crawlit.config import Settings
from crawlit.models import CrawlRunResult, NormalizedJob, RawJob


def test_settings_loads_from_env(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "anon-key")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "service-key")
    s = Settings.from_env()
    assert s.supabase_url == "https://example.supabase.co"
    assert s.stale_days == 7


def test_normalized_job_rejects_invalid_work_mode():
    raw = RawJob(
        source="topcv",
        source_job_id="123",
        job_url="https://topcv.vn/123",
        title="Backend Python",
        company_name="ABC Tech",
        location_raw="Ninh Kiều, Cần Thơ",
        salary_raw="15 - 20 triệu",
        description_text="Python FastAPI",
        raw_payload={},
    )
    assert raw.source == "topcv"
    job = NormalizedJob(
        dedupe_hash="abc",
        title=raw.title,
        title_norm="backend python",
        company_name=raw.company_name,
        company_norm="abc tech",
        district="Ninh Kiều",
        location_raw=raw.location_raw,
        work_mode="onsite",
        role_category="software_dev",
        level="junior",
        skills=["Python"],
        exp_years_min=1.0,
        salary_raw=raw.salary_raw,
        salary_min_vnd=15_000_000,
        salary_max_vnd=20_000_000,
        is_negotiable=False,
        primary_source="topcv",
        source_urls={"topcv": raw.job_url},
        description_text=raw.description_text,
    )
    assert job.work_mode == "onsite"
    res = CrawlRunResult(source="topcv", status="success", jobs_fetched=1, jobs_new=1, jobs_updated=0)
    assert res.error_message is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_models.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'crawlit'`.

- [ ] **Step 3: Create scaffolding, SQL migration, `config.py`, and `models.py`**

Create `pyproject.toml` (with `src` layout and `pytest` pythonpath), `requirements.txt`, `.env.example`, `.gitignore`, `supabase/migrations/001_init_schema.sql` (defining `crawl_runs`, `raw_jobs`, `jobs`, views `v_jobs_summary`, `v_skill_stats`, `v_company_stats`, and public read-only RLS policies), `src/crawlit/config.py`, and `src/crawlit/models.py`.

- [ ] **Step 4: Install package in editable mode and run test to verify it passes**

Run: `pip install -e ".[dev]" && pytest tests/test_models.py -v`
Expected: PASS (2 passed).

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml requirements.txt .env.example .gitignore supabase/ src/crawlit/__init__.py src/crawlit/config.py src/crawlit/models.py tests/test_models.py
git commit -m "chore: scaffold project, Supabase schema, config, and Pydantic models"
```

---

### Task 2: IT Relevance Filter & Cần Thơ Location / Work-Mode Classifier

**Files:**
- Create: `src/crawlit/processing/__init__.py`, `src/crawlit/processing/filter_it.py`
- Test: `tests/test_filter_it.py`

**Interfaces:**
- Consumes: `RawJob` (`src/crawlit/models.py`)
- Produces:
  - `FilterDecision(BaseModel)`: `is_valid: bool`, `reason: str | None`, `work_mode: Literal["onsite", "hybrid", "remote"]`, `district: str | None`
  - `evaluate_job_relevance(job: RawJob) -> FilterDecision`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_filter_it.py
from crawlit.models import RawJob
from crawlit.processing.filter_it import evaluate_job_relevance


def _make_job(title: str, location: str, desc: str = "") -> RawJob:
    return RawJob(
        source="topcv",
        source_job_id="1",
        job_url="https://example.com/1",
        title=title,
        company_name="Công ty A",
        location_raw=location,
        salary_raw="Thỏa thuận",
        description_text=desc,
        raw_payload={},
    )


def test_accepts_cantho_it_onsite_and_extracts_district():
    res = evaluate_job_relevance(_make_job("Lập trình viên Backend Java", "Quận Ninh Kiều, Cần Thơ"))
    assert res.is_valid is True
    assert res.work_mode == "onsite"
    assert res.district == "Ninh Kiều"


def test_rejects_non_it_and_non_cantho_workplace():
    non_it = evaluate_job_relevance(_make_job("Nhân viên Kinh doanh Phần mềm", "Cần Thơ", "Bán hàng, chăm sóc khách hàng"))
    assert non_it.is_valid is False

    hcm_only = evaluate_job_relevance(_make_job("Frontend ReactJS Developer", "Toàn quốc", "Làm việc trực tiếp tại Quận 1, TP.HCM"))
    assert hcm_only.is_valid is False


def test_accepts_remote_job_as_remote_mode():
    res = evaluate_job_relevance(_make_job("Senior Python Developer (Remote)", "Cần Thơ / Remote", "100% Remote"))
    assert res.is_valid is True
    assert res.work_mode == "remote"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_filter_it.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'crawlit.processing.filter_it'`.

- [ ] **Step 3: Implement `evaluate_job_relevance` in `src/crawlit/processing/filter_it.py`**

Implement positive IT keyword matching, negative non-IT title exclusions (sales, accounting, telemarketing, etc.), 9 Cần Thơ district normalizations, `work_mode` detection (`remote`, `hybrid`, `onsite`), and rejection of "Toàn quốc" jobs whose body specifies only HCM/HN onsite.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_filter_it.py -v`
Expected: PASS (3 passed).

- [ ] **Step 5: Commit**

```bash
git add src/crawlit/processing/ tests/test_filter_it.py
git commit -m "feat: add IT relevance filter and Can Tho work-mode classifier"
```

---

### Task 3: Vietnamese Salary Parser

**Files:**
- Create: `src/crawlit/processing/salary.py`
- Test: `tests/test_salary.py`

**Interfaces:**
- Produces:
  - `ParsedSalary(BaseModel)`: `salary_min_vnd: int | None`, `salary_max_vnd: int | None`, `is_negotiable: bool`
  - `parse_salary(salary_raw: str | None, usd_to_vnd: int = 25_000) -> ParsedSalary`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_salary.py
from crawlit.processing.salary import parse_salary


def test_parse_salary_vietnamese_variants():
    r1 = parse_salary("15 - 20 triệu")
    assert (r1.salary_min_vnd, r1.salary_max_vnd, r1.is_negotiable) == (15_000_000, 20_000_000, False)

    r2 = parse_salary("Tới 25 triệu")
    assert (r2.salary_min_vnd, r2.salary_max_vnd, r2.is_negotiable) == (None, 25_000_000, False)

    r3 = parse_salary("1,000 - 1,500 USD", usd_to_vnd=25_000)
    assert (r3.salary_min_vnd, r3.salary_max_vnd, r3.is_negotiable) == (25_000_000, 37_500_000, False)

    r4 = parse_salary("Thỏa thuận")
    assert (r4.salary_min_vnd, r4.salary_max_vnd, r4.is_negotiable) == (None, None, True)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_salary.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'crawlit.processing.salary'`.

- [ ] **Step 3: Implement `parse_salary` in `src/crawlit/processing/salary.py`**

Handle `"triệu"`/`"tr"`, `"USD"`/`"$"`, `"tới"`/`"up to"`, `"từ"`/`"from"`, single values, comma/dot thousand separators, and `"thỏa thuận"`/`"cạnh tranh"`/`"negotiable"`.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_salary.py -v`
Expected: PASS (1 passed).

- [ ] **Step 5: Commit**

```bash
git add src/crawlit/processing/salary.py tests/test_salary.py
git commit -m "feat: add Vietnamese and USD salary parser"
```

---

### Task 4: Role/Level/Skills Enricher & Dedupe Hasher

**Files:**
- Create: `src/crawlit/processing/enricher.py`, `src/crawlit/processing/dedupe.py`
- Test: `tests/test_enricher_dedupe.py`

**Interfaces:**
- Consumes: `RawJob`, `FilterDecision`, `ParsedSalary`
- Produces:
  - `enrich_job(raw: RawJob, decision: FilterDecision, salary: ParsedSalary) -> NormalizedJob` (`src/crawlit/processing/enricher.py`)
  - `normalize_text(text: str) -> str` and `compute_dedupe_hash(company_name: str, title: str, work_mode: str) -> str` (`src/crawlit/processing/dedupe.py`)

- [ ] **Step 1: Write the failing test**

```python
# tests/test_enricher_dedupe.py
from crawlit.models import RawJob
from crawlit.processing.dedupe import compute_dedupe_hash
from crawlit.processing.enricher import enrich_job
from crawlit.processing.filter_it import FilterDecision
from crawlit.processing.salary import ParsedSalary


def test_dedupe_hash_matches_across_casing_and_company_suffixes():
    h1 = compute_dedupe_hash("Công ty TNHH ABC Tech", "Backend Developer (Python)", "onsite")
    h2 = compute_dedupe_hash("ABC Tech", "backend developer python", "onsite")
    assert h1 == h2


def test_enrich_job_extracts_role_level_and_skills():
    raw = RawJob(
        source="topcv",
        source_job_id="99",
        job_url="https://topcv.vn/99",
        title="Junior Fullstack Developer (React / Node.js)",
        company_name="FPT Software Cần Thơ",
        location_raw="Ninh Kiều, Cần Thơ",
        salary_raw="12 - 18 triệu",
        description_text="Yêu cầu 1 năm kinh nghiệm React, TypeScript, Node.js, PostgreSQL, Docker.",
        raw_payload={},
    )
    job = enrich_job(
        raw,
        FilterDecision(is_valid=True, reason=None, work_mode="onsite", district="Ninh Kiều"),
        ParsedSalary(salary_min_vnd=12_000_000, salary_max_vnd=18_000_000, is_negotiable=False),
    )
    assert job.role_category == "software_dev"
    assert job.level == "junior"
    assert {"React", "TypeScript", "Node.js", "PostgreSQL", "Docker"}.issubset(set(job.skills))
    assert job.exp_years_min == 1.0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_enricher_dedupe.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `dedupe.py` and `enricher.py`**

Implement Vietnamese accent-insensitive/punctuation-stripped normalization (removing common Vietnamese company prefixes like `công ty tnhh`, `công ty cổ phần`), SHA-256 hashing, and keyword dictionaries for `role_category`, `level`, `skills`, and `exp_years_min`.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_enricher_dedupe.py -v`
Expected: PASS (2 passed).

- [ ] **Step 5: Commit**

```bash
git add src/crawlit/processing/dedupe.py src/crawlit/processing/enricher.py tests/test_enricher_dedupe.py
git commit -m "feat: add job enricher and cross-board dedupe hasher"
```

---

### Task 5: Base Scraper & 4 MVP Source Adapters

**Files:**
- Create: `src/crawlit/scrapers/__init__.py`, `src/crawlit/scrapers/base.py`
- Create: `src/crawlit/scrapers/vieclamcantho.py`, `src/crawlit/scrapers/topcv.py`, `src/crawlit/scrapers/careerviet.py`, `src/crawlit/scrapers/vietnamworks.py`
- Create: `tests/fixtures/vieclamcantho.html`, `tests/fixtures/topcv.html`, `tests/fixtures/careerviet.html`, `tests/fixtures/vietnamworks.json`
- Test: `tests/test_scrapers.py`

**Interfaces:**
- Consumes: `Settings`, `RawJob`
- Produces:
  - `BaseScraper` (`src/crawlit/scrapers/base.py`): `source_name: str`, `fetch_jobs(max_pages: int = 5) -> list[RawJob]`, `parse_listing(content: str) -> list[RawJob]`
  - `get_scrapers(sources: list[str] | None = None, settings: Settings | None = None) -> list[BaseScraper]` (`src/crawlit/scrapers/__init__.py`)

- [ ] **Step 1: Write the failing test with offline fixtures**

```python
# tests/test_scrapers.py
from pathlib import Path
from crawlit.scrapers import get_scrapers

FIXTURES = Path(__file__).parent / "fixtures"


def test_all_four_mvp_scrapers_parse_fixtures():
    scrapers = {s.source_name: s for s in get_scrapers()}
    assert set(scrapers) == {"vieclamcantho", "topcv", "careerviet", "vietnamworks"}

    ext_map = {
        "vieclamcantho": "vieclamcantho.html",
        "topcv": "topcv.html",
        "careerviet": "careerviet.html",
        "vietnamworks": "vietnamworks.json",
    }
    for name, filename in ext_map.items():
        content = (FIXTURES / filename).read_text(encoding="utf-8")
        jobs = scrapers[name].parse_listing(content)
        assert len(jobs) >= 1
        assert jobs[0].source == name
        assert jobs[0].title
        assert jobs[0].job_url.startswith("http")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_scrapers.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `BaseScraper`, 4 MVP adapters, and representative offline fixtures**

Implement `BaseScraper` with `httpx.Client`, realistic User-Agent, 1–3s jittered sleep, and 3-attempt exponential backoff on 429/5xx. Implement `parse_listing` + `fetch_jobs` for `vieclamcantho`, `topcv`, `careerviet`, and `vietnamworks`.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_scrapers.py -v`
Expected: PASS (1 passed).

- [ ] **Step 5: Commit**

```bash
git add src/crawlit/scrapers/ tests/fixtures/ tests/test_scrapers.py
git commit -m "feat: add BaseScraper and 4 MVP source adapters with fixture tests"
```

---

### Task 6: Supabase Repository, Isolated Crawl Pipeline & CLI

**Files:**
- Create: `src/crawlit/db.py`, `src/crawlit/pipeline.py`, `scripts/run_crawl.py`
- Test: `tests/test_pipeline.py`

**Interfaces:**
- Consumes: `Settings`, `RawJob`, `NormalizedJob`, `CrawlRunResult`, `BaseScraper`, `evaluate_job_relevance`, `parse_salary`, `enrich_job`
- Produces:
  - `SupabaseRepository` (`src/crawlit/db.py`): `start_run(source: str) -> str`, `finish_run(run_id: str, result: CrawlRunResult) -> None`, `upsert_raw_jobs(run_id: str, jobs: list[RawJob]) -> None`, `upsert_normalized_jobs(jobs: list[NormalizedJob]) -> tuple[int, int]`, `mark_stale_jobs_inactive(stale_days: int) -> int`, `fetch_jobs_dataframe(...) -> pd.DataFrame`
  - `run_crawl_pipeline(scrapers: list[BaseScraper], repo: SupabaseRepository, stale_days: int = 7) -> list[CrawlRunResult]` (`src/crawlit/pipeline.py`)

- [ ] **Step 1: Write the failing test**

```python
# tests/test_pipeline.py
from crawlit.models import RawJob
from crawlit.pipeline import run_crawl_pipeline


class _FailingScraper:
    source_name = "broken_source"
    def fetch_jobs(self, max_pages: int = 5):
        raise RuntimeError("HTTP 403 Forbidden")


class _FakeScraper:
    source_name = "topcv"
    def fetch_jobs(self, max_pages: int = 5):
        return [
            RawJob(
                source="topcv",
                source_job_id="101",
                job_url="https://topcv.vn/101",
                title="Python Developer",
                company_name="Cần Thơ Tech",
                location_raw="Ninh Kiều, Cần Thơ",
                salary_raw="15 - 20 triệu",
                description_text="Python, FastAPI, PostgreSQL",
                raw_payload={},
            )
        ]


class _MemoryRepo:
    def __init__(self):
        self.runs = {}
        self.jobs = {}
        self.stale_called = False

    def start_run(self, source: str) -> str:
        rid = f"run-{source}"
        self.runs[rid] = {"source": source, "status": "running"}
        return rid

    def finish_run(self, run_id: str, result) -> None:
        self.runs[run_id] = result

    def upsert_raw_jobs(self, run_id: str, jobs) -> None:
        pass

    def upsert_normalized_jobs(self, jobs):
        new_c, upd_c = 0, 0
        for j in jobs:
            if j.dedupe_hash in self.jobs:
                existing = self.jobs[j.dedupe_hash]
                existing.source_urls.update(j.source_urls)
                upd_c += 1
            else:
                self.jobs[j.dedupe_hash] = j
                new_c += 1
        return new_c, upd_c

    def mark_stale_jobs_inactive(self, stale_days: int) -> int:
        self.stale_called = True
        return 0


def test_pipeline_isolates_failing_source_and_upserts_valid_source():
    repo = _MemoryRepo()
    results = run_crawl_pipeline([_FailingScraper(), _FakeScraper()], repo, stale_days=7)
    assert len(results) == 2
    assert results[0].status == "failed"
    assert "403" in (results[0].error_message or "")
    assert results[1].status == "success"
    assert results[1].jobs_new == 1
    assert repo.stale_called is True
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_pipeline.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `db.py`, `pipeline.py`, and `scripts/run_crawl.py`**

Implement `SupabaseRepository` (merging `source_urls` on existing `dedupe_hash` and preserving `first_seen_at`), `run_crawl_pipeline` with `try/except` per scraper, and CLI `scripts/run_crawl.py --sources all|topcv,... --max-pages 5`.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_pipeline.py -v`
Expected: PASS (1 passed).

- [ ] **Step 5: Commit**

```bash
git add src/crawlit/db.py src/crawlit/pipeline.py scripts/run_crawl.py tests/test_pipeline.py
git commit -m "feat: add Supabase repository, isolated crawl pipeline, and CLI"
```

---

### Task 7: 4-Sheet Excel Exporter & CLI

**Files:**
- Create: `src/crawlit/export_excel.py`, `scripts/run_export.py`
- Test: `tests/test_export_excel.py`

**Interfaces:**
- Produces:
  - `export_jobs_to_excel(df: pd.DataFrame, filters_summary: dict[str, str] | None = None) -> bytes` (`src/crawlit/export_excel.py`)

- [ ] **Step 1: Write the failing test**

```python
# tests/test_export_excel.py
from io import BytesIO
import openpyxl
import pandas as pd
from crawlit.export_excel import export_jobs_to_excel

EXPECTED_SHEETS = ["Tong_Quan", "Danh_Sach_Viec_Lam", "Thong_Ke_Ky_Nang", "Thong_Ke_Cong_Ty"]


def test_export_empty_dataframe_produces_valid_4_sheets():
    data = export_jobs_to_excel(pd.DataFrame(), {"Nguồn": "Tất cả"})
    wb = openpyxl.load_workbook(BytesIO(data))
    assert wb.sheetnames == EXPECTED_SHEETS


def test_export_populated_dataframe_formats_sheets_and_counts():
    df = pd.DataFrame([
        {
            "title": "Python Dev",
            "company_name": "ABC Tech",
            "district": "Ninh Kiều",
            "work_mode": "onsite",
            "role_category": "software_dev",
            "level": "junior",
            "skills": ["Python", "SQL"],
            "salary_min_vnd": 15_000_000,
            "salary_max_vnd": 20_000_000,
            "is_negotiable": False,
            "primary_source": "topcv",
            "source_urls": {"topcv": "https://topcv.vn/1"},
            "first_seen_at": "2026-12-01T00:00:00+00:00",
            "last_seen_at": "2026-12-18T00:00:00+00:00",
            "is_active": True,
        }
    ])
    data = export_jobs_to_excel(df, {"Địa điểm": "Cần Thơ"})
    wb = openpyxl.load_workbook(BytesIO(data))
    assert wb.sheetnames == EXPECTED_SHEETS
    assert wb["Danh_Sach_Viec_Lam"].max_row == 2
    assert wb["Thong_Ke_Ky_Nang"].max_row == 3
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_export_excel.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `export_jobs_to_excel` and `scripts/run_export.py`**

Build the 4 sheets with `openpyxl`: freeze pane `A2`, auto-fit column widths, `#,##0` VND number format, clickable hyperlinks on job URLs, and safe empty-DataFrame handling.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_export_excel.py -v`
Expected: PASS (2 passed).

- [ ] **Step 5: Commit**

```bash
git add src/crawlit/export_excel.py scripts/run_export.py tests/test_export_excel.py
git commit -m "feat: add 4-sheet Excel exporter and CLI"
```

---

### Task 8: Streamlit Dashboard, GitHub Actions Workflow & Setup README

**Files:**
- Create: `app/dashboard.py`, `.github/workflows/crawl.yml`
- Modify: `README.md`
- Test: `tests/test_dashboard.py`

**Interfaces:**
- Consumes: `Settings`, `SupabaseRepository.fetch_jobs_dataframe`, `export_jobs_to_excel`
- Produces:
  - `compute_kpis(df: pd.DataFrame) -> dict[str, Any]` and `render_dashboard(df: pd.DataFrame) -> None` (`app/dashboard.py`)

- [ ] **Step 1: Write the failing test**

```python
# tests/test_dashboard.py
import pandas as pd
from streamlit.testing.v1 import AppTest
from app.dashboard import compute_kpis


def test_compute_kpis_handles_empty_dataframe():
    kpis = compute_kpis(pd.DataFrame())
    assert kpis["total_active"] == 0
    assert kpis["median_salary_vnd"] is None


def test_dashboard_empty_state_renders(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "anon-key")
    monkeypatch.setattr("app.dashboard.load_jobs_data", lambda: pd.DataFrame())
    at = AppTest.from_file("app/dashboard.py").run(timeout=15)
    assert not at.exception
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_dashboard.py -v`
Expected: FAIL with `ModuleNotFoundError` / missing `app/dashboard.py`.

- [ ] **Step 3: Implement `app/dashboard.py`, `.github/workflows/crawl.yml`, and `README.md`**

Implement `app/dashboard.py` with sidebar filters, 6 KPI/Plotly blocks, detail table with links, and `st.download_button` calling `export_jobs_to_excel`. Add `.github/workflows/crawl.yml` (`cron: "0 1 * * *"` + `workflow_dispatch`) and update `README.md` with Supabase SQL setup, GitHub Secrets, and Streamlit Cloud deployment steps.

- [ ] **Step 4: Run full test suite**

Run: `pytest -v`
Expected: PASS (all tests across all 7 test files pass).

- [ ] **Step 5: Commit**

```bash
git add app/dashboard.py .github/workflows/crawl.yml README.md tests/test_dashboard.py
git commit -m "feat: add Streamlit dashboard, GitHub Actions workflow, and setup guide"
```
