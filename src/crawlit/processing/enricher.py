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

SKILL_GROUP_ORDER: tuple[str, ...] = (
    "Backend",
    "Frontend",
    "Mobile",
    "Data/AI & LLM",
    "Cloud/DevOps/CI-CD",
    "QA/Testing",
    "ERP/BI/Tools",
    "Other",
)

# (label, group, regex_pattern)
SKILL_CATALOG: tuple[tuple[str, str, str], ...] = (
    # Backend
    ("Python", "Backend", r"\bpython\b"),
    ("Java", "Backend", r"\bjava\b"),
    ("PHP", "Backend", r"\bphp\b"),
    ("C#", "Backend", r"\bc#(?![\w])|\bdotnet\b|\basp\.net\b|(?<![a-z0-9/])\.net\b"),
    ("Go", "Backend", r"\bgolang\b"),
    ("Node.js", "Backend", r"\bnode\.?js\b"),
    ("Laravel", "Backend", r"\blaravel\b"),
    ("Spring Boot", "Backend", r"\bspring\s*boot\b"),
    ("FastAPI", "Backend", r"\bfastapi\b"),
    ("Django", "Backend", r"\bdjango\b"),
    ("Express.js", "Backend", r"\bexpress\.?js\b"),
    ("NestJS", "Backend", r"\bnest\.?js\b"),
    ("Ruby", "Backend", r"\bruby(?:\s+on\s+rails)?\b|\brails\b"),
    ("Rust", "Backend", r"\brust\b"),
    ("GraphQL", "Backend", r"\bgraphql\b"),
    ("REST API", "Backend", r"\brest(?:ful)?\s*api\b"),
    ("SQL", "Backend", r"\bsql\b"),
    ("PostgreSQL", "Backend", r"\bpostgres(?:ql)?\b"),
    ("MySQL", "Backend", r"\bmysql\b"),
    ("MongoDB", "Backend", r"\bmongodb\b"),
    ("Redis", "Backend", r"\bredis\b"),
    ("SQL Server", "Backend", r"\bsql\s*server\b|\bmssql\b"),
    ("Oracle DB", "Backend", r"\boracle\b"),
    # Frontend
    ("JavaScript", "Frontend", r"\bjavascript\b|\bjs\b"),
    ("TypeScript", "Frontend", r"\btypescript\b|\bts\b"),
    ("React", "Frontend", r"\breact(?!\s+native)(?:\.?js)?\b"),
    ("Vue", "Frontend", r"\bvue(?:\.?js)?\b"),
    ("Angular", "Frontend", r"\bangular\b"),
    ("Next.js", "Frontend", r"\bnext\.?js\b"),
    ("Nuxt.js", "Frontend", r"\bnuxt(?:\.?js)?\b"),
    ("Tailwind CSS", "Frontend", r"\btailwind(?:\s*css)?\b"),
    ("HTML/CSS", "Frontend", r"\bhtml5?\b|\bcss3?\b"),
    # Mobile
    ("Flutter", "Mobile", r"\bflutter\b"),
    ("React Native", "Mobile", r"\breact\s+native\b"),
    ("Kotlin", "Mobile", r"\bkotlin\b"),
    ("Swift", "Mobile", r"\bswift\b"),
    ("Android", "Mobile", r"\bandroid\b"),
    ("iOS", "Mobile", r"\bios\b"),
    # Data/AI & LLM
    ("Machine Learning", "Data/AI & LLM", r"\bmachine\s+learning\b"),
    ("Deep Learning", "Data/AI & LLM", r"\bdeep\s+learning\b"),
    ("AI / LLM", "Data/AI & LLM", r"\bllm\b|\bgenai\b|\bgenerative\s+ai\b|\bopenai\b|\bprompt\s+engineering\b|\bai\s+agent\b|\bai\s+engineer\b"),
    ("RAG / LangChain", "Data/AI & LLM", r"\brag\b|\blangchain\b|\bllamaindex\b"),
    ("PyTorch", "Data/AI & LLM", r"\bpytorch\b"),
    ("TensorFlow", "Data/AI & LLM", r"\btensorflow\b"),
    ("Pandas", "Data/AI & LLM", r"\bpandas\b"),
    ("Spark", "Data/AI & LLM", r"\b(?:apache\s+)?spark\b|\bpyspark\b"),
    ("Airflow", "Data/AI & LLM", r"\bairflow\b"),
    ("dbt", "Data/AI & LLM", r"\bdbt\b"),
    ("ETL", "Data/AI & LLM", r"\betl\b"),
    # Cloud/DevOps/CI-CD
    ("Docker", "Cloud/DevOps/CI-CD", r"\bdocker\b"),
    ("Kubernetes", "Cloud/DevOps/CI-CD", r"\bkubernetes\b|\bk8s\b"),
    ("AWS", "Cloud/DevOps/CI-CD", r"\baws\b"),
    ("Azure", "Cloud/DevOps/CI-CD", r"\bazure\b"),
    ("GCP", "Cloud/DevOps/CI-CD", r"\bgcp\b|google cloud"),
    ("Linux", "Cloud/DevOps/CI-CD", r"\blinux\b"),
    ("Git", "Cloud/DevOps/CI-CD", r"\bgit\b"),
    ("CI/CD", "Cloud/DevOps/CI-CD", r"\bci\s*/?\s*cd\b"),
    ("GitHub Actions", "Cloud/DevOps/CI-CD", r"\bgithub\s+actions\b"),
    ("GitLab CI", "Cloud/DevOps/CI-CD", r"\bgitlab\s+ci\b"),
    ("Jenkins", "Cloud/DevOps/CI-CD", r"\bjenkins\b"),
    ("Terraform", "Cloud/DevOps/CI-CD", r"\bterraform\b"),
    ("Nginx", "Cloud/DevOps/CI-CD", r"\bnginx\b"),
    ("Kafka", "Cloud/DevOps/CI-CD", r"\bkafka\b"),
    # QA/Testing
    ("Selenium", "QA/Testing", r"\bselenium\b"),
    ("Playwright", "QA/Testing", r"\bplaywright\b"),
    ("Cypress", "QA/Testing", r"\bcypress\b"),
    ("Appium", "QA/Testing", r"\bappium\b"),
    ("JMeter", "QA/Testing", r"\bjmeter\b"),
    ("Postman", "QA/Testing", r"\bpostman\b"),
    # ERP/BI/Tools
    ("Odoo", "ERP/BI/Tools", r"\bodoo\b"),
    ("SAP", "ERP/BI/Tools", r"\bsap\b"),
    ("Power BI", "ERP/BI/Tools", r"\bpower\s*bi\b"),
    ("Tableau", "ERP/BI/Tools", r"\btableau\b"),
    ("Looker", "ERP/BI/Tools", r"\blooker\b"),
    ("Figma", "ERP/BI/Tools", r"\bfigma\b"),
    ("Jira", "ERP/BI/Tools", r"\bjira\b"),
)

_SKILL_PATTERNS: tuple[tuple[str, str], ...] = tuple(
    (label, pattern) for label, _group, pattern in SKILL_CATALOG
)

SKILL_GROUPS: dict[str, str] = {
    label: group for label, group, _pattern in SKILL_CATALOG
}


def get_skill_group(skill: str) -> str:
    """Return the taxonomy group for a canonical skill label, or 'Other'."""
    return SKILL_GROUPS.get(skill, "Other")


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
