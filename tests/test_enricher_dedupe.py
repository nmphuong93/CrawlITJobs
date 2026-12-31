from crawlit.models import RawJob
from crawlit.processing.dedupe import compute_dedupe_hash
from crawlit.processing.enricher import (
    SKILL_CATALOG,
    SKILL_GROUP_ORDER,
    enrich_job,
    extract_skills,
    get_skill_group,
)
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


def test_extract_skills_covers_all_seven_groups():
    title = "AI Engineer / Mobile & DevOps"
    desc = (
        "Xây dựng hệ thống LLM, RAG với LangChain, PyTorch, Airflow, Redis, Kafka. "
        "Hỗ trợ React Native, Kotlin, Swift, Tailwind CSS, GitHub Actions, Terraform, "
        "Cypress, SAP, Tableau và Figma."
    )
    skills = extract_skills(title, desc)
    expected = {
        "AI / LLM",
        "RAG / LangChain",
        "PyTorch",
        "Airflow",
        "Redis",
        "Kafka",
        "React Native",
        "Kotlin",
        "Swift",
        "Tailwind CSS",
        "GitHub Actions",
        "Terraform",
        "Cypress",
        "SAP",
        "Tableau",
        "Figma",
    }
    assert expected.issubset(set(skills))
    assert len(skills) == len(set(skills))


def test_extract_skills_avoids_common_false_positives():
    skills = extract_skills(
        "Lập trình viên Mobile",
        "Tuyển nhân sự Giao Hàng Express có tinh thần ai cũng hỗ trợ nhau, "
        "xem thêm tại https://company.net và https://example.com/doc#section (mục#1), "
        "sẵn sàng go-live với React Native.",
    )
    assert "AI / LLM" not in skills
    assert "Go" not in skills
    assert "React" not in skills
    assert "Express.js" not in skills
    assert "C#" not in skills
    assert "React Native" in skills

    positive = extract_skills("Backend", "Kinh nghiệm C#, ExpressJS và ASP.NET Core.")
    assert {"Express.js", "C#"}.issubset(set(positive))


def test_skill_group_lookup_and_catalog_consistency():
    assert get_skill_group("FastAPI") == "Backend"
    assert get_skill_group("AI / LLM") == "Data/AI & LLM"
    assert get_skill_group("GitHub Actions") == "Cloud/DevOps/CI-CD"
    assert get_skill_group("Cypress") == "QA/Testing"
    assert get_skill_group("UnknownToolXYZ") == "Other"
    for label, group, _pattern in SKILL_CATALOG:
        assert group in SKILL_GROUP_ORDER
        assert get_skill_group(label) == group
