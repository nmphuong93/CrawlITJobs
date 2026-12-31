from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from crawlit.scrapers import get_scrapers
from crawlit.scrapers.jobspy_adapter import dataframe_to_raw_jobs
from crawlit.scrapers.topcv import TopCVScraper
from crawlit.scrapers.topdev import TopDevScraper
from crawlit.scrapers.vieclamcantho import ViecLamCanThoScraper

FIXTURES = Path(__file__).parent / "fixtures"


def test_all_default_and_explicit_scrapers_parse_fixtures():
    default_scrapers = {s.source_name: s for s in get_scrapers()}
    assert set(default_scrapers) == {
        "vieclamcantho",
        "topcv",
        "vietnamworks",
        "topdev",
        "careerviet",
        "jobspy",
    }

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
    assert len(topcv_jobs) == 1
    assert topcv_jobs[0].title == "Backend Python Developer"
    assert topcv_jobs[0].source_job_id == "tc-202"


def test_topcv_parse_live_search_markup():
    html = """
    <div class="job-item-search-result
                 bg-highlight job-ta"
         data-job-id="2364787" data-job-position="1">
        <div class="body">
            <div class="body-content">
                <div class="title-block">
                    <h3 class="title">
                        <a target="_blank" href="https://www.topcv.vn/brand/acme/tuyen-dung/python-dev-j2364787.html?ta_source=JobSearchList_LinkDetail&amp;u_sr_id=abc">
                            <span>Python Developer</span>
                        </a>
                    </h3>
                    <a class="company" href="https://www.topcv.vn/brand/acme?id=1">
                        <label class="label label-primary">Kim cương</label>
                        <span class="company-name">Công ty TNHH Acme Cần Thơ</span>
                    </a>
                    <div class="box-right">
                        <label class="title-salary">15 - 22 triệu</label>
                    </div>
                </div>
                <div class="info">
                    <div class="label-content">
                        <a href="/tim-viec-lam-moi-nhat-tai-can-tho-l20" class="address truncate">
                            <span class="city-text">Cần Thơ &amp; 2 nơi khác</span>
                        </a>
                        <label class="exp"><span>Không yêu cầu</span></label>
                    </div>
                </div>
                <div class="icon">
                    <label class="address mobile-hidden label-update">Đăng 4 ngày trước</label>
                </div>
            </div>
        </div>
    </div>
    """
    jobs = TopCVScraper().parse_listing(html)
    assert len(jobs) == 1
    job = jobs[0]
    assert job.source == "topcv"
    assert job.source_job_id == "2364787"
    assert job.job_url == "https://www.topcv.vn/brand/acme/tuyen-dung/python-dev-j2364787.html"
    assert job.title == "Python Developer"
    assert job.company_name == "Công ty TNHH Acme Cần Thơ"
    assert job.location_raw == "Cần Thơ & 2 nơi khác"
    assert job.salary_raw == "15 - 22 triệu"
    assert job.description_text == ""


def test_topcv_fetch_jobs_uses_scrapling_and_dedupes_clamped_pages(monkeypatch):
    import crawlit.scrapers.topcv as topcv_module

    html = (FIXTURES / "topcv.html").read_text(encoding="utf-8")
    calls = []

    class _FakeFetcher:
        @staticmethod
        def get(url, **kwargs):
            calls.append((url, kwargs))
            return SimpleNamespace(status=200, encoding="utf-8", body=html.encode("utf-8"))

    monkeypatch.setattr(topcv_module, "Fetcher", _FakeFetcher)
    monkeypatch.setattr(TopCVScraper, "polite_sleep", lambda self: None)

    jobs = TopCVScraper().fetch_jobs(max_pages=3)
    assert len(jobs) == 1
    assert len(calls) == 2
    assert calls[0][0] == (
        "https://www.topcv.vn/tim-viec-lam-cong-nghe-thong-tin-tai-can-tho-l20cr257?page=1"
    )
    assert calls[1][0].endswith("?page=2")
    assert calls[0][1]["impersonate"] == "chrome"


def test_topcv_fetch_html_retries_on_cloudflare_block(monkeypatch):
    import crawlit.scrapers.topcv as topcv_module

    responses = [
        SimpleNamespace(status=429, encoding="utf-8", body=b"<html>Just a moment...</html>"),
        SimpleNamespace(status=200, encoding="utf-8", body=b"<html><body>ok</body></html>"),
    ]
    calls = []

    class _FakeFetcher:
        @staticmethod
        def get(url, **kwargs):
            calls.append(kwargs)
            return responses.pop(0)

    monkeypatch.setattr(topcv_module, "Fetcher", _FakeFetcher)
    monkeypatch.setattr(topcv_module.time, "sleep", lambda _: None)

    assert TopCVScraper().fetch_html("https://www.topcv.vn/test") == "<html><body>ok</body></html>"
    assert len(calls) == 2
    assert calls[0]["impersonate"] == "chrome"
    assert calls[1]["impersonate"] == "chrome136"


def test_topcv_fetch_html_uses_proxy_and_triggers_stealth_fallback(monkeypatch):
    import crawlit.scrapers.topcv as topcv_module
    from crawlit.config import Settings

    fetcher_calls = []
    stealthy_calls = []

    class _BlockedFetcher:
        @staticmethod
        def get(url, **kwargs):
            fetcher_calls.append(kwargs)
            return SimpleNamespace(status=403, encoding="utf-8", body=b"<html>Just a moment...</html>")

    class _FakeStealthyFetcher:
        @staticmethod
        def fetch(url, **kwargs):
            stealthy_calls.append(kwargs)
            return SimpleNamespace(status=200, encoding="utf-8", body=b"<html>stealth ok</html>")

    monkeypatch.setattr(topcv_module, "Fetcher", _BlockedFetcher)
    monkeypatch.setattr(topcv_module, "StealthyFetcher", _FakeStealthyFetcher)
    monkeypatch.setattr(topcv_module.time, "sleep", lambda _: None)

    settings = Settings(
        supabase_url="",
        supabase_anon_key="",
        supabase_service_role_key="",
        topcv_proxy="http://user:pass@proxy.example:8080",
    )
    scraper = TopCVScraper(settings)
    html = scraper.fetch_html("https://www.topcv.vn/test")

    assert html == "<html>stealth ok</html>"
    assert len(fetcher_calls) == 3
    assert all(call["proxy"] == "http://user:pass@proxy.example:8080" for call in fetcher_calls)
    assert len(stealthy_calls) == 1
    assert stealthy_calls[0]["proxy"] == "http://user:pass@proxy.example:8080"
    assert stealthy_calls[0]["solve_cloudflare"] is True
    assert stealthy_calls[0]["network_idle"] is False
    assert stealthy_calls[0]["retries"] == 1
    assert scraper._use_stealthy is True

    # Subsequent pages go straight to StealthyFetcher without retrying blocked Fetcher.
    scraper.fetch_html("https://www.topcv.vn/page/2")
    assert len(fetcher_calls) == 3
    assert len(stealthy_calls) == 2


def test_topdev_fetch_uses_scrapling_proxy_and_stealth_fallback(monkeypatch):
    import crawlit.scrapers.topdev as topdev_module
    from crawlit.config import Settings

    fixture = (FIXTURES / "topdev.json").read_text(encoding="utf-8")
    fetcher_calls = []
    stealthy_calls = []

    class _BlockedFetcher:
        @staticmethod
        def get(url, **kwargs):
            fetcher_calls.append(kwargs)
            return SimpleNamespace(status=403, encoding="utf-8", body=b'{"detail":"Forbidden"}')

    class _FakeStealthyFetcher:
        @staticmethod
        def fetch(url, **kwargs):
            stealthy_calls.append(kwargs)
            return SimpleNamespace(status=200, encoding="utf-8", body=fixture.encode("utf-8"))

    monkeypatch.setattr(topdev_module, "Fetcher", _BlockedFetcher)
    monkeypatch.setattr(topdev_module, "StealthyFetcher", _FakeStealthyFetcher)
    monkeypatch.setattr(topdev_module.time, "sleep", lambda _: None)

    settings = Settings(
        supabase_url="",
        supabase_anon_key="",
        supabase_service_role_key="",
        topcv_proxy="http://user:pass@proxy.example:8080",
    )
    scraper = TopDevScraper(settings)
    jobs = scraper.fetch_jobs(max_pages=1)

    assert len(jobs) == 1
    assert jobs[0].title == "Backend Python / FastAPI Developer"
    assert len(fetcher_calls) == 3
    assert all(call["proxy"] == "http://user:pass@proxy.example:8080" for call in fetcher_calls)
    assert len(stealthy_calls) == 1
    assert stealthy_calls[0]["proxy"] == "http://user:pass@proxy.example:8080"
    assert stealthy_calls[0]["solve_cloudflare"] is True
    assert stealthy_calls[0]["network_idle"] is False
    assert stealthy_calls[0]["retries"] == 1
    assert scraper._use_stealthy is True

    # Subsequent pages go straight to StealthyFetcher without retrying Fetcher.
    scraper.fetch_text("https://api.topdev.vn/td/v2/jobs?page=2")
    assert len(fetcher_calls) == 3
    assert len(stealthy_calls) == 2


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


def test_careerviet_fetch_jobs_stops_on_repeated_clamped_page(monkeypatch):
    from crawlit.scrapers.careerviet import CareerVietScraper

    html = (FIXTURES / "careerviet.html").read_text(encoding="utf-8")
    calls = []

    def _fake_get_text(self, url):
        calls.append(url)
        return html

    monkeypatch.setattr(CareerVietScraper, "get_text", _fake_get_text)
    monkeypatch.setattr(CareerVietScraper, "polite_sleep", lambda self: None)

    jobs = CareerVietScraper().fetch_jobs(max_pages=5)
    assert len(jobs) >= 1
    assert len(calls) == 2
