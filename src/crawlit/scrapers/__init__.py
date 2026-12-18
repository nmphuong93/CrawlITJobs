from __future__ import annotations

from crawlit.config import Settings
from crawlit.scrapers.base import BaseScraper
from crawlit.scrapers.careerviet import CareerVietScraper
from crawlit.scrapers.topcv import TopCVScraper
from crawlit.scrapers.vieclamcantho import ViecLamCanThoScraper
from crawlit.scrapers.vietnamworks import VietnamWorksScraper

SCRAPER_REGISTRY: dict[str, type[BaseScraper]] = {
    "vieclamcantho": ViecLamCanThoScraper,
    "topcv": TopCVScraper,
    "careerviet": CareerVietScraper,
    "vietnamworks": VietnamWorksScraper,
}


def get_scrapers(
    sources: list[str] | None = None,
    settings: Settings | None = None,
) -> list[BaseScraper]:
    """Instantiate requested scrapers (or all 4 MVP scrapers when sources is None)."""
    selected = list(SCRAPER_REGISTRY.keys()) if not sources else sources
    scrapers: list[BaseScraper] = []
    for name in selected:
        key = name.strip().lower()
        if key not in SCRAPER_REGISTRY:
            raise ValueError(f"Unknown scraper source: {name}")
        scrapers.append(SCRAPER_REGISTRY[key](settings=settings))
    return scrapers
