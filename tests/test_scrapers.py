from pathlib import Path

import pandas as pd

from crawlit.scrapers import get_scrapers
from crawlit.scrapers.jobspy_adapter import dataframe_to_raw_jobs
from crawlit.scrapers.vieclamcantho import ViecLamCanThoScraper

FIXTURES = Path(__file__).parent / "fixtures"


def test_all_default_and_explicit_scrapers_parse_fixtures():
    default_scrapers = {s.source_name: s for s in get_scrapers()}
    assert set(default_scrapers) == {"vieclamcantho", "vietnamworks", "topdev", "careerviet", "jobspy"}

    explicit_topcv = get_scrapers(["topcv"])[0]
    assert explicit_topcv.source_name == "topcv"

    ext_map = {
        "vieclamcantho": "vieclamcantho.html",
        "careerviet": "careerviet.html",
        "vietnamworks": "vietnamworks.json",
        "topdev": "topdev.json",
    }
    for name, filename in ext_map.items():
        content = (FIXTURES / filename).read_text(encoding="utf-8")
        jobs = default_scrapers[name].parse_listing(content)
        assert len(jobs) >= 1
        assert jobs[0].source == name
        assert jobs[0].title
        assert jobs[0].job_url.startswith("http")

    topcv_jobs = explicit_topcv.parse_listing((FIXTURES / "topcv.html").read_text(encoding="utf-8"))
    assert len(topcv_jobs) >= 1


def test_vieclamcantho_parse_detail_extracts_jd_sections():
    html = """
    <div class="job-description"><h4>Mô tả công việc</h4><p>Phát triển API Python FastAPI.</p></div>
    <div class="job-description"><h4>Yêu cầu ứng viên</h4><p>1 năm kinh nghiệm PostgreSQL, Docker.</p></div>
    """
    text = ViecLamCanThoScraper().parse_detail(html)
    assert "FastAPI" in text
    assert "PostgreSQL" in text


def test_jobspy_dataframe_to_raw_jobs():
    df = pd.DataFrame(
        [
            {
                "id": "li-1",
                "site": "linkedin",
                "job_url": "https://linkedin.com/jobs/view/1",
                "title": "Software Engineer",
                "company": "Mekong Dev",
                "location": "Can Tho, Vietnam",
                "min_amount": 1000,
                "max_amount": 1500,
                "currency": "USD",
                "description": "React, Node.js",
            }
        ]
    )
    jobs = dataframe_to_raw_jobs(df)
    assert len(jobs) == 1
    assert jobs[0].source == "jobspy"
    assert jobs[0].salary_raw == "1000 - 1500 USD"
