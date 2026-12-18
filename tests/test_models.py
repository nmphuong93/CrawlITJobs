from crawlit.config import Settings
from crawlit.models import CrawlRunResult, NormalizedJob, RawJob


def test_settings_loads_from_env(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "anon-key")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "service-key")
    s = Settings.from_env()
    assert s.supabase_url == "https://example.supabase.co"
    assert s.stale_days == 7


def test_normalized_job_and_run_result():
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
    res = CrawlRunResult(
        source="topcv",
        status="success",
        jobs_fetched=1,
        jobs_new=1,
        jobs_updated=0,
    )
    assert res.error_message is None
