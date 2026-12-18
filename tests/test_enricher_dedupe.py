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
