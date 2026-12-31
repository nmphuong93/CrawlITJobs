from __future__ import annotations

import re
import unicodedata

from pydantic import BaseModel

from crawlit.models import RawJob, WorkMode

CAN_THO_DISTRICTS: tuple[str, ...] = (
    "Ninh Kiều",
    "Bình Thủy",
    "Cái Răng",
    "Ô Môn",
    "Thốt Nốt",
    "Phong Điền",
    "Cờ Đỏ",
    "Vĩnh Thạnh",
    "Thới Lai",
)

_IT_POSITIVE_KEYWORDS: tuple[str, ...] = (
    "developer",
    "lập trình",
    "lap trinh",
    "software",
    "phần mềm",
    "phan mem",
    "backend",
    "frontend",
    "fullstack",
    "full-stack",
    "mobile",
    "android",
    "ios",
    "flutter",
    "react",
    "vue",
    "angular",
    "python",
    "java",
    "php",
    ".net",
    "dotnet",
    "c#",
    "golang",
    "node",
    "typescript",
    "javascript",
    "qa",
    "qc",
    "tester",
    "kiểm thử",
    "kiem thu",
    "business analyst",
    "product owner",
    "scrum master",
    "project manager",
    "data analyst",
    "data engineer",
    "ai engineer",
    "machine learning",
    "devops",
    "sysadmin",
    "system admin",
    "quản trị mạng",
    "quan tri mang",
    "quản trị hệ thống",
    "it support",
    "it helpdesk",
    "helpdesk",
    "kỹ thuật viên it",
    "ky thuat vien it",
    "nhân viên it",
    "nhan vien it",
    "chuyên viên it",
    "chuyen vien it",
    "erp",
    "an toàn thông tin",
    "security",
    "cybersecurity",
    "cloud",
    "sql",
    "database",
    "kỹ thuật hệ thống",
    "ky thuat he thong",
    "system administrator",
    "exchange administrator",
    "network engineer",
    "kỹ sư phần mềm",
    "ky su phan mem",
    "công nghệ thông tin",
    "cong nghe thong tin",
    "cntt",
    "ai intern",
    "ai internship",
    "ai (internship)",
    "thực tập ai",
    "thuc tap ai",
    "artificial intelligence",
    "trí tuệ nhân tạo",
    "tri tue nhan tao",
    "llm",
    "genai",
    "data scientist",
    "automation test",
    "manual test",
)

_NON_IT_TITLE_EXCLUSIONS: tuple[str, ...] = (
    "kinh doanh",
    "bán hàng",
    "ban hang",
    "sales",
    "telesale",
    "kế toán",
    "ke toan",
    "hành chính",
    "hanh chinh",
    "nhân sự",
    "nhan su",
    "thu ngân",
    "thu ngan",
    "tài xế",
    "tai xe",
    "bảo vệ",
    "bao ve",
    "giáo viên",
    "giao vien",
    "marketing",
    "chăm sóc khách hàng",
    "cham soc khach hang",
)

_STRONG_IT_TITLE_OVERRIDES: tuple[str, ...] = (
    "developer",
    "lập trình",
    "lap trinh",
    "software engineer",
    "qa",
    "qc",
    "tester",
    "devops",
    "sysadmin",
    "it support",
    "helpdesk",
    "data engineer",
    "data analyst",
    "business analyst",
    "quản trị mạng",
)

_NON_CANTHO_CITY_MARKERS: tuple[str, ...] = (
    "tp.hcm",
    "tp hcm",
    "hồ chí minh",
    "ho chi minh",
    "sài gòn",
    "hà nội",
    "ha noi",
    "đà nẵng",
    "da nang",
    "bình dương",
    "đồng nai",
)


class FilterDecision(BaseModel):
    """Result of evaluating whether a RawJob is a valid Can Tho IT posting."""

    is_valid: bool
    reason: str | None = None
    work_mode: WorkMode = "onsite"
    district: str | None = None


def _strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text.lower().replace("đ", "d"))
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def _contains_any(text_lower: str, keywords: tuple[str, ...]) -> bool:
    for kw in keywords:
        if len(kw) <= 3 and kw.isalpha():
            if re.search(rf"\b{re.escape(kw)}\b", text_lower):
                return True
        elif kw in text_lower:
            return True
    return False


def _detect_work_mode(title_lower: str, loc_lower: str, desc_lower: str) -> WorkMode:
    combined = f"{title_lower} {loc_lower} {desc_lower}"
    if any(k in combined for k in ("remote", "làm việc từ xa", "lam viec tu xa", "wfh", "work from home")):
        return "remote"
    if any(k in combined for k in ("hybrid", "kết hợp", "linh hoạt tại nhà")):
        return "hybrid"
    return "onsite"


def _extract_district(location_raw: str, desc_text: str) -> str | None:
    combined_ascii = _strip_accents(f"{location_raw} {desc_text}")
    for district in CAN_THO_DISTRICTS:
        if _strip_accents(district) in combined_ascii:
            return district
    return None


def evaluate_job_relevance(job: RawJob) -> FilterDecision:
    """Filter out non-IT spam and non-Can-Tho onsite postings, and classify work_mode/district."""
    title_lower = job.title.lower()
    loc_lower = job.location_raw.lower()
    desc_lower = job.description_text.lower()

    # 1. Check non-IT title exclusions unless strong IT role override is present
    if _contains_any(title_lower, _NON_IT_TITLE_EXCLUSIONS) and not _contains_any(
        title_lower, _STRONG_IT_TITLE_OVERRIDES
    ):
        return FilterDecision(is_valid=False, reason="non_it_title")

    # 2. Must match positive IT keywords in title or description
    if not (_contains_any(title_lower, _IT_POSITIVE_KEYWORDS) or _contains_any(desc_lower, _IT_POSITIVE_KEYWORDS)):
        return FilterDecision(is_valid=False, reason="missing_it_keywords")

    work_mode = _detect_work_mode(title_lower, loc_lower, desc_lower)
    district = _extract_district(job.location_raw, job.description_text)

    # 3. Location check: accept remote, or explicit Can Tho, reject "Toàn quốc" with only other cities
    has_can_tho = "cần thơ" in loc_lower or "can tho" in _strip_accents(loc_lower) or district is not None
    if work_mode != "remote" and not has_can_tho:
        return FilterDecision(is_valid=False, reason="non_cantho_location", work_mode=work_mode)

    if work_mode != "remote" and "toàn quốc" in loc_lower:
        if any(city in desc_lower for city in _NON_CANTHO_CITY_MARKERS) and "cần thơ" not in desc_lower:
            return FilterDecision(is_valid=False, reason="nationwide_other_city_onsite", work_mode=work_mode)

    return FilterDecision(
        is_valid=True,
        reason=None,
        work_mode=work_mode,
        district=district,
    )
