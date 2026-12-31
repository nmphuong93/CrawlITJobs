from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

from app.dashboard import _extract_job_url, compute_kpis

DASHBOARD_PATH = Path(__file__).resolve().parent.parent / "app" / "dashboard.py"


def test_compute_kpis_handles_empty_dataframe():
    kpis = compute_kpis(pd.DataFrame())
    assert kpis["total_active"] == 0
    assert kpis["median_salary_vnd"] is None
    assert kpis["disclosed_salary_pct"] == 0.0


def test_dashboard_empty_state_renders(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "")
    at = AppTest.from_file(DASHBOARD_PATH).run(timeout=20)
    assert not at.exception


def test_extract_job_url_prefers_primary_source():
    row = pd.Series({"primary_source": "topdev", "source_urls": {"vieclamcantho": "https://a", "topdev": "https://b"}})
    assert _extract_job_url(row) == "https://b"
    assert _extract_job_url(pd.Series({"primary_source": "topdev", "source_urls": None})) == ""


def _render_two_month_app() -> None:
    import pandas as pd
    from app.dashboard import render_dashboard

    jobs_df = pd.DataFrame(
        [
            {
                "title": "Python Dev",
                "company_name": "Cty A",
                "company_norm": "cty a",
                "district": "Ninh Kiều",
                "work_mode": "onsite",
                "role_category": "software_dev",
                "level": "junior",
                "skills": ["Python"],
                "salary_raw": "12-15tr",
                "salary_min_vnd": 12_000_000,
                "salary_max_vnd": 15_000_000,
                "is_negotiable": False,
                "primary_source": "vieclamcantho",
                "source_urls": {"vieclamcantho": "https://example.com/1"},
                "first_seen_at": "2026-11-10T08:00:00Z",
                "last_seen_at": "2026-11-20T08:00:00Z",
                "is_active": False,
            },
            {
                "title": "AI Engineer 1",
                "company_name": "Cty B",
                "company_norm": "cty b",
                "district": "Ninh Kiều",
                "work_mode": "hybrid",
                "role_category": "data_ai",
                "level": "middle",
                "skills": ["AI / LLM", "Python"],
                "salary_raw": "20-30tr",
                "salary_min_vnd": 20_000_000,
                "salary_max_vnd": 30_000_000,
                "is_negotiable": False,
                "primary_source": "topdev",
                "source_urls": {"topdev": "https://example.com/2"},
                "first_seen_at": "2026-12-05T08:00:00Z",
                "last_seen_at": "2026-12-20T08:00:00Z",
                "is_active": True,
            },
            {
                "title": "AI Engineer 2",
                "company_name": "Cty C",
                "company_norm": "cty c",
                "district": "Cái Răng",
                "work_mode": "onsite",
                "role_category": "data_ai",
                "level": "junior",
                "skills": ["AI / LLM"],
                "salary_raw": "15-20tr",
                "salary_min_vnd": 15_000_000,
                "salary_max_vnd": 20_000_000,
                "is_negotiable": False,
                "primary_source": "topcv",
                "source_urls": {"topcv": "https://example.com/3"},
                "first_seen_at": "2026-12-09T08:00:00Z",
                "last_seen_at": "2026-12-22T08:00:00Z",
                "is_active": True,
            },
            {
                "title": "AI Engineer 3",
                "company_name": "Cty D",
                "company_norm": "cty d",
                "district": "Ninh Kiều",
                "work_mode": "remote",
                "role_category": "data_ai",
                "level": "middle",
                "skills": ["AI / LLM"],
                "salary_raw": "Thỏa thuận",
                "salary_min_vnd": None,
                "salary_max_vnd": None,
                "is_negotiable": True,
                "primary_source": "vietnamworks",
                "source_urls": {"vietnamworks": "https://example.com/4"},
                "first_seen_at": "2026-12-12T08:00:00Z",
                "last_seen_at": "2026-12-28T08:00:00Z",
                "is_active": True,
            },
        ]
    )
    runs_df = pd.DataFrame(
        [
            {"source": "vieclamcantho", "started_at": "2026-12-10T01:00:00Z", "status": "success", "jobs_fetched": 15, "jobs_new": 5, "jobs_updated": 3},
            {"source": "topcv", "started_at": "2026-12-10T01:00:00Z", "status": "failed", "jobs_fetched": 0, "jobs_new": 0, "jobs_updated": 0},
        ]
    )
    render_dashboard(jobs_df, runs_df=runs_df)


def _render_single_month_app() -> None:
    import pandas as pd
    from app.dashboard import render_dashboard

    jobs_df = pd.DataFrame(
        [
            {
                "title": "Backend Dev",
                "company_name": "Cty A",
                "company_norm": "cty a",
                "district": "Ninh Kiều",
                "work_mode": "onsite",
                "role_category": "software_dev",
                "level": "junior",
                "skills": ["Python"],
                "salary_raw": "12-15tr",
                "salary_min_vnd": 12_000_000,
                "salary_max_vnd": 15_000_000,
                "is_negotiable": False,
                "primary_source": "vieclamcantho",
                "source_urls": {"vieclamcantho": "https://example.com/1"},
                "first_seen_at": "2026-11-10T08:00:00Z",
                "last_seen_at": "2026-11-20T08:00:00Z",
                "is_active": True,
            }
        ]
    )
    render_dashboard(jobs_df, runs_df=pd.DataFrame())


def test_dashboard_monthly_momentum_and_source_health():
    at = AppTest.from_function(_render_two_month_app).run(timeout=20)
    assert not at.exception
    metric_labels = [m.label for m in at.metric]
    assert "Tin mới trong tháng" in metric_labels
    assert any("Cảnh báo độ phủ nguồn" in w.value for w in at.warning)


def test_dashboard_single_month_fallback_no_exception():
    at = AppTest.from_function(_render_single_month_app).run(timeout=20)
    assert not at.exception
    assert any(m.value == "Chưa có dữ liệu" for m in at.metric)


def test_dashboard_regex_keyword_search_and_empty_runs_health():
    at = AppTest.from_function(_render_two_month_app).run(timeout=20)
    assert not at.exception
    # Searching regex metacharacters like C++ must not crash
    at.sidebar.text_input[0].set_value("C++").run(timeout=20)
    assert not at.exception
    assert any("Chưa có dữ liệu việc làm phù hợp" in i.value for i in at.info)
    # Source health warning still renders even when filtered jobs are empty
    assert any("Cảnh báo độ phủ nguồn" in w.value for w in at.warning)

    # Even with both jobs and runs empty, empty-state with runs_df=empty keeps source warning visible
    at_single = AppTest.from_function(_render_single_month_app).run(timeout=20)
    at_single.sidebar.text_input[0].set_value("C++").run(timeout=20)
    assert not at_single.exception
    assert any("Cảnh báo độ phủ nguồn" in w.value for w in at_single.warning)
