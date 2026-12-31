from crawlit.models import RawJob
from crawlit.processing.filter_it import evaluate_job_relevance


def _make_job(title: str, location: str, desc: str = "") -> RawJob:
    return RawJob(
        source="topcv",
        source_job_id="1",
        job_url="https://example.com/1",
        title=title,
        company_name="Công ty A",
        location_raw=location,
        salary_raw="Thỏa thuận",
        description_text=desc,
        raw_payload={},
    )


def test_accepts_cantho_it_onsite_and_extracts_district():
    res = evaluate_job_relevance(_make_job("Lập trình viên Backend Java", "Quận Ninh Kiều, Cần Thơ"))
    assert res.is_valid is True
    assert res.work_mode == "onsite"
    assert res.district == "Ninh Kiều"


def test_rejects_non_it_and_non_cantho_workplace():
    non_it = evaluate_job_relevance(
        _make_job("Nhân viên Kinh doanh Phần mềm", "Cần Thơ", "Bán hàng, chăm sóc khách hàng")
    )
    assert non_it.is_valid is False

    hcm_only = evaluate_job_relevance(
        _make_job("Frontend ReactJS Developer", "Toàn quốc", "Làm việc trực tiếp tại Quận 1, TP.HCM")
    )
    assert hcm_only.is_valid is False


def test_accepts_remote_job_as_remote_mode():
    res = evaluate_job_relevance(_make_job("Senior Python Developer (Remote)", "Cần Thơ / Remote", "100% Remote"))
    assert res.is_valid is True
    assert res.work_mode == "remote"


def test_accepts_system_engineer_and_ai_internship_in_can_tho():
    sys_admin = evaluate_job_relevance(
        _make_job("Nhân viên Kỹ thuật hệ thống (Exchange Administrator)", "Cần Thơ")
    )
    assert sys_admin.is_valid is True

    ai_intern = evaluate_job_relevance(_make_job("Project cum AI (Internship)", "Cần Thơ", "Thực tập AI"))
    assert ai_intern.is_valid is True
