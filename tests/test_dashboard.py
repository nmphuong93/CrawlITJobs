from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

from app.dashboard import compute_kpis

DASHBOARD_PATH = Path(__file__).resolve().parent.parent / "app" / "dashboard.py"


def test_compute_kpis_handles_empty_dataframe():
    kpis = compute_kpis(pd.DataFrame())
    assert kpis["total_active"] == 0
    assert kpis["median_salary_vnd"] is None
    assert kpis["disclosed_salary_pct"] == 0.0


def test_dashboard_empty_state_renders(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_ANON_KEY", raising=False)
    at = AppTest.from_file(DASHBOARD_PATH).run(timeout=20)
    assert not at.exception
