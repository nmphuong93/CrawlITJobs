from __future__ import annotations

import numpy as np
import pandas as pd

from crawlit.db import SupabaseRepository
from crawlit.processing.analytics import (
    CORE_SOURCES,
    compute_district_distribution,
    compute_monthly_kpis,
    compute_salary_by_role_level,
    compute_skill_momentum,
    midpoint_salary_series,
    previous_month,
    summarize_source_health,
)
from scripts import backfill_skills
from scripts.backfill_skills import run_skill_backfill


class _FakeBackfillRepo:
    def __init__(self, rows):
        self._rows = rows
        self.updates: list[tuple[str, list[str]]] = []

    def fetch_jobs_for_skill_backfill(self, limit: int = 5000):
        return self._rows[:limit]

    def update_job_skills(self, job_id: str, skills: list[str]) -> None:
        self.updates.append((job_id, skills))


def test_backfill_skills_dry_run_and_apply():
    rows = [
        {
            "id": "job-1",
            "title": "AI Engineer",
            "description_text": "Xây dựng RAG với LangChain và FastAPI.",
            "skills": ["FastAPI"],
        },
        {
            "id": "job-2",
            "title": "Python Developer",
            "description_text": "Dùng Python và Docker.",
            "skills": ["Docker", "Python"],
        },
    ]

    dry_repo = _FakeBackfillRepo(rows)
    dry_stats = run_skill_backfill(dry_repo, dry_run=True)
    assert dry_stats == {"scanned": 2, "changed": 1, "updated": 0, "unchanged": 1}
    assert dry_repo.updates == []

    apply_repo = _FakeBackfillRepo(rows)
    apply_stats = run_skill_backfill(apply_repo, dry_run=False)
    assert apply_stats == {"scanned": 2, "changed": 1, "updated": 1, "unchanged": 1}
    assert len(apply_repo.updates) == 1
    assert apply_repo.updates[0][0] == "job-1"
    assert {"AI / LLM", "FastAPI", "RAG / LangChain"}.issubset(set(apply_repo.updates[0][1]))


def _sample_jobs_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            # 2026-11 (prev month): 4 new jobs
            {
                "first_seen_at": "2026-11-05T08:00:00Z",
                "last_seen_at": "2026-11-20T08:00:00Z",
                "is_active": False,
                "company_norm": "cty a",
                "role_category": "software_dev",
                "level": "junior",
                "district": "Ninh Kiều",
                "skills": ["Python", "Docker", "Python"],
                "salary_min_vnd": 12_000_000,
                "salary_max_vnd": 16_000_000,
                "is_negotiable": False,
            },
            {
                "first_seen_at": "2026-11-10T08:00:00Z",
                "last_seen_at": "2026-12-05T08:00:00Z",
                "is_active": True,
                "company_norm": "cty b",
                "role_category": "software_dev",
                "level": "middle",
                "district": "Cái Răng",
                "skills": ["Python", "React"],
                "salary_min_vnd": 18_000_000,
                "salary_max_vnd": 22_000_000,
                "is_negotiable": False,
            },
            {
                "first_seen_at": "2026-11-15T08:00:00Z",
                "last_seen_at": "2026-11-25T08:00:00Z",
                "is_active": False,
                "company_norm": "cty c",
                "role_category": "qa_tester",
                "level": "junior",
                "district": "Ninh Kiều",
                "skills": ["Playwright"],
                "salary_min_vnd": None,
                "salary_max_vnd": None,
                "is_negotiable": True,
            },
            {
                "first_seen_at": "2026-11-20T08:00:00Z",
                "last_seen_at": "2026-11-28T08:00:00Z",
                "is_active": False,
                "company_norm": "cty d",
                "role_category": "software_dev",
                "level": "junior",
                "district": "",
                "skills": ["Python"],
                "salary_min_vnd": 10_000_000,
                "salary_max_vnd": 14_000_000,
                "is_negotiable": False,
            },
            # 2026-12 (current month): 4 new jobs
            {
                "first_seen_at": "2026-12-02T08:00:00Z",
                "last_seen_at": "2026-12-20T08:00:00Z",
                "is_active": True,
                "company_norm": "cty a",
                "role_category": "data_ai",
                "level": "middle",
                "district": "Ninh Kiều",
                "skills": ["AI / LLM", "Python"],
                "salary_min_vnd": 25_000_000,
                "salary_max_vnd": 35_000_000,
                "is_negotiable": False,
            },
            {
                "first_seen_at": "2026-12-08T08:00:00Z",
                "last_seen_at": "2026-12-22T08:00:00Z",
                "is_active": True,
                "company_norm": "cty e",
                "role_category": "data_ai",
                "level": "junior",
                "district": "Ninh Kiều",
                "skills": ["AI / LLM", "Docker"],
                "salary_min_vnd": 15_000_000,
                "salary_max_vnd": 21_000_000,
                "is_negotiable": False,
            },
            {
                "first_seen_at": "2026-12-12T08:00:00Z",
                "last_seen_at": "2026-12-28T08:00:00Z",
                "is_active": True,
                "company_norm": "cty f",
                "role_category": "data_ai",
                "level": "middle",
                "district": "Bình Thủy",
                "skills": ["AI / LLM", "FastAPI"],
                "salary_min_vnd": None,
                "salary_max_vnd": None,
                "is_negotiable": True,
            },
            {
                "first_seen_at": "2026-12-18T08:00:00Z",
                "last_seen_at": "2026-12-29T08:00:00Z",
                "is_active": True,
                "company_norm": "cty g",
                "role_category": "software_dev",
                "level": "junior",
                "district": "Ninh Kiều",
                "skills": ["Docker", "Python"],
                "salary_min_vnd": 14_000_000,
                "salary_max_vnd": 18_000_000,
                "is_negotiable": False,
            },
        ]
    )


def test_previous_month_and_monthly_kpis():
    assert previous_month("2026-01") == "2025-12"
    df = _sample_jobs_df()

    kpis_dec = compute_monthly_kpis(df, "2026-12")
    assert kpis_dec["has_prev_data"] is True
    assert kpis_dec["new_jobs"] == 4
    assert kpis_dec["new_jobs_delta"] == 0
    # 4 new in Dec + 1 carried over from Nov (last_seen_at 2026-12-05)
    assert kpis_dec["active_jobs"] == 5
    assert kpis_dec["median_salary_vnd"] == 18_000_000
    assert kpis_dec["median_salary_delta_vnd"] == 4_000_000

    kpis_nov = compute_monthly_kpis(df, "2026-11")
    assert kpis_nov["has_prev_data"] is False
    assert kpis_nov["new_jobs_delta"] is None
    assert kpis_nov["median_salary_delta_vnd"] is None


def test_skill_momentum_ranking_and_fallback():
    df = _sample_jobs_df()

    mom_dec = compute_skill_momentum(df, "2026-12", min_jobs=3)
    assert list(mom_dec["skill"]) == ["AI / LLM"]
    row = mom_dec.iloc[0]
    assert row["group"] == "Data/AI & LLM"
    assert row["current_count"] == 3
    assert row["prev_count"] == 0
    assert row["delta_pp"] == 75.0
    assert row["status"] == "Mới nổi"

    mom_filtered = compute_skill_momentum(df, "2026-12", min_jobs=2, group_filter=["Backend"])
    assert list(mom_filtered["skill"]) == ["Python"]
    assert mom_filtered.iloc[0]["status"] == "Giảm"

    mom_nov = compute_skill_momentum(df, "2026-11", min_jobs=3)
    assert list(mom_nov["skill"]) == ["Python"]
    assert mom_nov.iloc[0]["status"] == "Chưa có tháng trước"
    assert pd.isna(mom_nov.iloc[0]["delta_pp"])


def test_salary_by_role_level_and_district_distribution():
    df = _sample_jobs_df()
    sal_tbl = compute_salary_by_role_level(df)
    assert not sal_tbl.empty
    assert {"role_category", "level", "p25_vnd", "median_vnd", "p75_vnd"}.issubset(sal_tbl.columns)

    dist_tbl = compute_district_distribution(df)
    assert dist_tbl.iloc[0]["district"] == "Ninh Kiều"
    assert "Chưa rõ quận/huyện" in set(dist_tbl["district"])


def test_summarize_source_health_covers_all_core_sources():
    runs_df = pd.DataFrame(
        [
            {"source": "vieclamcantho", "started_at": "2026-12-10T01:00:00Z", "status": "success", "jobs_fetched": 20, "jobs_new": 5, "jobs_updated": 10},
            {"source": "topcv", "started_at": "2026-12-10T01:00:00Z", "status": "failed", "jobs_fetched": 0, "jobs_new": 0, "jobs_updated": 0},
            {"source": "topdev", "started_at": "2026-12-10T01:00:00Z", "status": "success", "jobs_fetched": 0, "jobs_new": 0, "jobs_updated": 0},
            {"source": "careerviet", "started_at": "2026-11-10T01:00:00Z", "status": "success", "jobs_fetched": 10, "jobs_new": 2, "jobs_updated": 3},
        ]
    )
    health = summarize_source_health(runs_df, month="2026-12")
    assert list(health["source"]) == list(CORE_SOURCES)
    warnings = dict(zip(health["source"], health["warning"]))
    assert warnings["vieclamcantho"] == ""
    assert warnings["topcv"] == "Lỗi toàn bộ"
    assert warnings["topdev"] == "0 tin thu thập"
    assert warnings["careerviet"] == "Không có lượt chạy"
    assert warnings["vietnamworks"] == "Không có lượt chạy"


def test_summarize_source_health_tiered_warnings():
    runs_df = pd.DataFrame(
        [
            {"source": "topcv", "started_at": "2026-12-10T01:00:00Z", "status": "success", "jobs_fetched": 10, "jobs_new": 1, "jobs_updated": 2},
            {"source": "topcv", "started_at": "2026-12-10T02:00:00Z", "status": "failed", "jobs_fetched": 0, "jobs_new": 0, "jobs_updated": 0},
            {"source": "topcv", "started_at": "2026-12-10T03:00:00Z", "status": "failed", "jobs_fetched": 0, "jobs_new": 0, "jobs_updated": 0},
            {"source": "careerviet", "started_at": "2026-12-10T01:00:00Z", "status": "success", "jobs_fetched": 50, "jobs_new": 0, "jobs_updated": 0},
            *[{"source": "vietnamworks", "started_at": f"2026-12-{(i % 28) + 1:02d}T01:00:00Z", "status": "success", "jobs_fetched": 10, "jobs_new": 1, "jobs_updated": 1} for i in range(1, 20)],
            {"source": "vietnamworks", "started_at": "2026-12-11T01:00:00Z", "status": "failed", "jobs_fetched": 0, "jobs_new": 0, "jobs_updated": 0},
        ]
    )
    health = summarize_source_health(runs_df, month="2026-12")
    warnings = dict(zip(health["source"], health["warning"]))
    assert warnings["topcv"] == "Bị chặn / lỗi nặng"
    assert warnings["careerviet"] == "0 tin IT hợp lệ"
    assert warnings["vietnamworks"] == "Lỗi nhẹ"


def test_upsert_normalized_jobs_dedupes_within_batch():
    from crawlit.models import NormalizedJob

    class _MockResult:
        def __init__(self, data):
            self.data = data

    class _MockTable:
        def __init__(self, calls):
            self._calls = calls
            self._op = None

        def select(self, cols):
            self._op = "select"
            return self

        def in_(self, col, vals):
            return self

        def upsert(self, payload, on_conflict=None):
            self._op = "upsert"
            self._calls.append(("upsert", len(payload), [r["dedupe_hash"] for r in payload], payload[0]["source_urls"]))
            return self

        def execute(self):
            return _MockResult([])

    class _MockClient:
        def __init__(self):
            self.calls = []

        def table(self, name):
            return _MockTable(self.calls)

    repo = SupabaseRepository.__new__(SupabaseRepository)
    repo.client = _MockClient()
    j1 = NormalizedJob(
        dedupe_hash="same-hash",
        title="Python Dev",
        title_norm="python dev",
        company_name="Cty A",
        company_norm="cty a",
        work_mode="onsite",
        role_category="software_dev",
        level="junior",
        primary_source="careerviet",
        source_urls={"careerviet": "https://a/1"},
    )
    j2 = j1.model_copy(update={"source_urls": {"careerviet": "https://a/2"}})
    new_cnt, upd_cnt = repo.upsert_normalized_jobs([j1, j2])
    assert (new_cnt, upd_cnt) == (1, 0)
    assert repo.client.calls[0][1] == 1


def test_missing_columns_and_nan_role_level_safe():
    df = pd.DataFrame(
        [
            {"title": "Job 1", "role_category": np.nan, "level": None},
            {"title": "Job 2", "role_category": "software_dev", "level": ""},
        ]
    )
    mids = midpoint_salary_series(df)
    assert len(mids) == 2
    assert mids.isna().all()

    sal_tbl = compute_salary_by_role_level(df)
    assert set(sal_tbl["role_category"]) == {"other_it", "software_dev"}
    assert set(sal_tbl["level"]) == {"unknown"}
    assert "nan" not in set(sal_tbl["role_category"])
    assert "nan" not in set(sal_tbl["level"])

    runs_min = pd.DataFrame([{"source": "topcv", "started_at": "2026-12-10T01:00:00Z", "status": "success"}])
    health = summarize_source_health(runs_min, month="2026-12")
    topcv_row = health.loc[health["source"] == "topcv"].iloc[0]
    assert topcv_row["jobs_fetched"] == 0
    assert topcv_row["warning"] == "0 tin thu thập"


def test_skill_momentum_tie_breaking_order():
    df = pd.DataFrame(
        [
            # Prev month (2026-11): 2 jobs
            {"first_seen_at": "2026-11-01T00:00:00Z", "skills": ["Python", "Docker"]},
            {"first_seen_at": "2026-11-02T00:00:00Z", "skills": ["Python"]},
            # Current month (2026-12): 4 jobs
            # AI / LLM: 3/4 = 75%, prev 0/2 = 0% -> delta_pp = +75.0, delta_n = +3
            # Docker: 3/4 = 75%, prev 1/2 = 50% -> delta_pp = +25.0, delta_n = +2
            # Python: 3/4 = 75%, prev 2/2 = 100% -> delta_pp = -25.0, delta_n = +1
            {"first_seen_at": "2026-12-01T00:00:00Z", "skills": ["AI / LLM", "Docker", "Python"]},
            {"first_seen_at": "2026-12-02T00:00:00Z", "skills": ["AI / LLM", "Docker", "Python"]},
            {"first_seen_at": "2026-12-03T00:00:00Z", "skills": ["AI / LLM", "Docker", "Python"]},
            {"first_seen_at": "2026-12-04T00:00:00Z", "skills": []},
        ]
    )
    mom = compute_skill_momentum(df, "2026-12", min_jobs=3)
    assert list(mom["skill"]) == ["AI / LLM", "Docker", "Python"]
    assert list(mom["delta_pp"]) == [75.0, 25.0, -25.0]


class _FakeQueryResult:
    def __init__(self, data):
        self.data = data


class _FakeTableQuery:
    def __init__(self, rows, calls):
        self._rows = rows
        self._calls = calls
        self._gte = None
        self._lt = None
        self._range = (0, len(rows) - 1)
        self._update_payload = None
        self._eq_id = None

    def select(self, cols):
        self._calls.append(("select", cols))
        return self

    def gte(self, col, val):
        self._gte = (col, val)
        self._calls.append(("gte", col, val))
        return self

    def lt(self, col, val):
        self._lt = (col, val)
        self._calls.append(("lt", col, val))
        return self

    def order(self, col, desc=False):
        self._calls.append(("order", col, desc))
        return self

    def range(self, start, end):
        self._range = (start, end)
        self._calls.append(("range", start, end))
        return self

    def update(self, payload):
        self._update_payload = payload
        return self

    def eq(self, col, val):
        self._eq_id = (col, val)
        return self

    def execute(self):
        if self._update_payload is not None:
            self._calls.append(("update", self._eq_id, self._update_payload))
            return _FakeQueryResult([self._update_payload])
        start, end = self._range
        return _FakeQueryResult(self._rows[start : end + 1])


class _FakeClient:
    def __init__(self, tables):
        self._tables = tables
        self.calls = []

    def table(self, name):
        self.calls.append(("table", name))
        return _FakeTableQuery(self._tables.get(name, []), self.calls)


def test_supabase_repository_pagination_and_skill_update():
    many_jobs = [{"id": f"id-{i}", "last_seen_at": "2026-12-01T00:00:00Z"} for i in range(1250)]
    runs_rows = [{"id": "r-1", "source": "topcv", "started_at": "2026-12-10T00:00:00Z", "status": "success"}]

    repo = SupabaseRepository.__new__(SupabaseRepository)
    repo.client = _FakeClient({"jobs": many_jobs, "crawl_runs": runs_rows})

    df = repo.fetch_jobs_dataframe(limit=5000)
    assert len(df) == 1250

    runs_df = repo.fetch_crawl_runs_dataframe(month="2026-12")
    assert len(runs_df) == 1
    assert any(c[0] == "gte" and c[1] == "started_at" for c in repo.client.calls)
    assert any(c[0] == "lt" and c[1] == "started_at" for c in repo.client.calls)

    repo.update_job_skills("id-1", ["Python", "Docker"])
    update_calls = [c for c in repo.client.calls if c[0] == "update"]
    assert update_calls == [("update", ("id", "id-1"), {"skills": ["Python", "Docker"]})]


def test_backfill_skills_main_dry_run_cli(monkeypatch, capsys):
    class _FakeSettings:
        supabase_url = "https://example.supabase.co"
        supabase_service_role_key = ""
        supabase_anon_key = "anon-key"

    captured = {}

    class _FakeRepo:
        def __init__(self, url, key):
            captured["url"] = url
            captured["key"] = key

        def fetch_jobs_for_skill_backfill(self, limit=5000):
            return [{"id": "1", "title": "AI Engineer", "description_text": "LLM", "skills": []}]

        def update_job_skills(self, job_id, skills):
            raise AssertionError("dry-run must not update")

    monkeypatch.setattr(backfill_skills.Settings, "from_env", classmethod(lambda cls: _FakeSettings()))
    monkeypatch.setattr(backfill_skills, "SupabaseRepository", _FakeRepo)

    rc = backfill_skills.main(["--dry-run", "--limit", "10"])
    assert rc == 0
    assert captured["key"] == "anon-key"
    assert "[DRY-RUN] scanned=1 changed=1 updated=0 unchanged=0" in capsys.readouterr().out
