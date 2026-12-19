from __future__ import annotations

import random
import time
from abc import ABC, abstractmethod

import httpx
from scrapling.parser import Selector

from crawlit.config import Settings
from crawlit.models import RawJob

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


class BaseScraper(ABC):
    """Base HTTP scraper with polite delay and exponential backoff."""

    source_name: str = ""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or Settings.from_env()
        self.client = httpx.Client(
            timeout=20.0,
            follow_redirects=True,
            headers={
                "User-Agent": DEFAULT_USER_AGENT,
                "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
            },
        )

    def polite_sleep(self) -> None:
        delay = random.uniform(self.settings.request_delay_min, self.settings.request_delay_max)
        time.sleep(delay)

    def get_text(self, url: str, headers: dict[str, str] | None = None) -> str:
        """Fetch URL text with 3-attempt exponential backoff on 429/5xx or network errors."""
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                resp = self.client.get(url, headers=headers)
                if resp.status_code in (429, 500, 502, 503, 504):
                    raise httpx.HTTPStatusError(
                        f"Retryable status {resp.status_code}",
                        request=resp.request,
                        response=resp,
                    )
                resp.raise_for_status()
                return resp.text
            except (httpx.HTTPError, httpx.TimeoutException) as exc:
                last_exc = exc
                if attempt < 2:
                    time.sleep(2**attempt)
        raise RuntimeError(f"[{self.source_name}] Failed to fetch {url}: {last_exc}") from last_exc

    def post_json_text(self, url: str, json_body: dict, headers: dict[str, str] | None = None) -> str:
        """POST JSON payload with 3-attempt exponential backoff."""
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                resp = self.client.post(url, json=json_body, headers=headers)
                if resp.status_code in (429, 500, 502, 503, 504):
                    raise httpx.HTTPStatusError(
                        f"Retryable status {resp.status_code}",
                        request=resp.request,
                        response=resp,
                    )
                resp.raise_for_status()
                return resp.text
            except (httpx.HTTPError, httpx.TimeoutException) as exc:
                last_exc = exc
                if attempt < 2:
                    time.sleep(2**attempt)
        raise RuntimeError(f"[{self.source_name}] Failed to POST {url}: {last_exc}") from last_exc

    def parse_html(self, content: str) -> Selector:
        """Parse HTML content into a Scrapling Selector."""
        return Selector(content)

    @abstractmethod
    def parse_listing(self, content: str) -> list[RawJob]:
        """Parse raw HTML/JSON content into RawJob items."""

    @abstractmethod
    def fetch_jobs(self, max_pages: int = 5) -> list[RawJob]:
        """Crawl up to max_pages of listings."""
