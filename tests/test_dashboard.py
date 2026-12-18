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
