from pathlib import Path
from crawlit.scrapers import get_scrapers

FIXTURES = Path(__file__).parent / "fixtures"


def test_all_four_mvp_scrapers_parse_fixtures():
    scrapers = {s.source_name: s for s in get_scrapers()}
    assert set(scrapers) == {"vieclamcantho", "topcv", "careerviet", "vietnamworks"}

    ext_map = {
        "vieclamcantho": "vieclamcantho.html",
        "topcv": "topcv.html",
        "careerviet": "careerviet.html",
        "vietnamworks": "vietnamworks.json",
    }
    for name, filename in ext_map.items():
        content = (FIXTURES / filename).read_text(encoding="utf-8")
        jobs = scrapers[name].parse_listing(content)
        assert len(jobs) >= 1
        assert jobs[0].source == name
        assert jobs[0].title
        assert jobs[0].job_url.startswith("http")
