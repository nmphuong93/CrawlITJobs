from __future__ import annotations

import re

from crawlit.models import NormalizedJob, RawJob
from crawlit.processing.dedupe import compute_dedupe_hash, normalize_company, normalize_text
from crawlit.processing.filter_it import FilterDecision
from crawlit.processing.salary import ParsedSalary

_ROLE_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("qa_tester", ("qa", "qc", "tester", "kiểm thử", "automation test", "manual test")),
    ("devops_cloud", ("devops", "sre", "cloud engineer", "aws engineer", "kubernetes", "ci/cd")),
    ("data_ai", ("data analyst", "data engineer", "data scientist", "ai engineer", "machine learning", "bi analyst")),
    ("security", ("security", "an toàn thông tin", "cybersecurity", "pentest", "soc")),
    ("ba_pm", ("business analyst", "product owner", "product manager", "project manager", "scrum master", "ba/pm")),
    ("erp_deploy", ("erp", "triển khai phần mềm", "odoo", "sap", "crm")),
    (
        "it_support_infra",
        ("it support", "helpdesk", "quản trị mạng", "quản trị hệ thống", "sysadmin", "system admin", "kỹ thuật viên it"),
    ),
    (
        "software_dev",
        ("developer", "lập trình", "backend", "frontend", "fullstack", "full-stack", "mobile", "flutter", "android", "ios"),
    ),
)

_LEVEL_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("intern", ("intern", "thực tập", "thuc tap")),
    ("fresher", ("fresher", "mới tốt nghiệp", "moi tot nghiep")),
    ("lead", ("lead", "trưởng nhóm", "truong nhom", "architect", "principal", "head of")),
    ("senior", ("senior", "sr.", "chuyên viên cao cấp")),
    ("middle", ("middle", "mid-level", "mid level")),
    ("junior", ("junior", "jr.")),
)

_SKILL_PATTERNS: tuple[tuple[str, str], ...] = (
    ("Python", r"\bpython\b"),
    ("Java", r"\bjava\b"),
    ("JavaScript", r"\bjavascript\b|\bjs\b"),
    ("TypeScript", r"\btypescript\b|\bts\b"),
    ("PHP", r"\bphp\b"),
    ("C#", r"c#|\bdotnet\b|\.net"),
    ("Go", r"\bgolang\b"),
    ("Node.js", r"\bnode\.?js\b"),
    ("React", r"\breact(?:\.?js)?\b"),
    ("Vue", r"\bvue(?:\.?js)?\b"),
    ("Angular", r"\bangular\b"),
    ("Next.js", r"\bnext\.?js\b"),
    ("Flutter", r"\bflutter\b"),
    ("Laravel", r"\blaravel\b"),
    ("Spring Boot", r"\bspring\s*boot\b"),
    ("FastAPI", r"\bfastapi\b"),
    ("Django", r"\bdjango\b"),
    ("SQL", r"\bsql\b"),
    ("PostgreSQL", r"\bpostgres(?:ql)?\b"),
    ("MySQL", r"\bmysql\b"),
    ("MongoDB", r"\bmongodb\b"),
    ("Docker", r"\bdocker\b"),
    ("Kubernetes", r"\bkubernetes\b|\bk8s\b"),
    ("AWS", r"\baws\b"),
    ("Azure", r"\bazure\b"),
    ("GCP", r"\bgcp\b|google cloud"),
    ("Git", r"\bgit\b"),
    ("Linux", r"\blinux\b"),
    ("Selenium", r"\bselenium\b"),
    ("Playwright", r"\bplaywright\b"),
    ("Power BI", r"\bpower\s*bi\b"),
    ("Odoo", r"\bodoo\b"),
)


def classify_role(title: str, description: str) -> str:
    title_l = title.lower()
    for role, keywords in _ROLE_RULES:
        if any(kw in title_l for kw in keywords):
            return role
    combined = f"{title_l} {description.lower()}"
    for role, keywords in _ROLE_RULES:
        if any(kw in combined for kw in keywords):
            return role
    return "other_it"


def classify_level(title: str, description: str) -> str:
    combined = f"{title.lower()} {description.lower()}"
    for level, keywords in _LEVEL_RULES:
        if any(kw in combined for kw in keywords):
            return level
    return "unknown"


def extract_skills(title: str, description: str) -> list[str]:
    combined = f"{title} {description}"
    found: list[str] = []
    for label, pattern in _SKILL_PATTERNS:
        if re.search(pattern, combined, flags=re.IGNORECASE):
            found.append(label)
    return sorted(set(found))


def extract_exp_years(description: str) -> float | None:
    match = re.search(
        r"(\d+(?:[.,]\d+)?)\s*\+?\s*(?:năm|nam|years?|yrs?)\s*(?:kinh nghiệm|kinh nghiem|exp|experience)?",
        description,
        flags=re.IGNORECASE,
    )
    if not match:
        return None
    return float(match.group(1).replace(",", "."))


def enrich_job(raw: RawJob, decision: FilterDecision, salary: ParsedSalary) -> NormalizedJob:
    """Transform a filtered RawJob into an enriched NormalizedJob."""
    return NormalizedJob(
        dedupe_hash=compute_dedupe_hash(raw.company_name, raw.title, decision.work_mode),
        title=raw.title.strip(),
        title_norm=normalize_text(raw.title),
        company_name=raw.company_name.strip(),
        company_norm=normalize_company(raw.company_name),
        district=decision.district,
        location_raw=raw.location_raw.strip(),
        work_mode=decision.work_mode,
        role_category=classify_role(raw.title, raw.description_text),
        level=classify_level(raw.title, raw.description_text),
        skills=extract_skills(raw.title, raw.description_text),
        exp_years_min=extract_exp_years(raw.description_text),
        salary_raw=raw.salary_raw.strip(),
        salary_min_vnd=salary.salary_min_vnd,
        salary_max_vnd=salary.salary_max_vnd,
        is_negotiable=salary.is_negotiable,
        primary_source=raw.source,
        source_urls={raw.source: raw.job_url},
        description_text=raw.description_text.strip(),
        posted_at=raw.posted_at,
        deadline_at=raw.deadline_at,
    )
