from __future__ import annotations

import logging
import random
import time
from urllib.parse import urljoin, urlsplit, urlunsplit

from scrapling.fetchers import Fetcher, StealthyFetcher

from crawlit.models import RawJob
from crawlit.scrapers.base import BaseScraper

logger = logging.getLogger(__name__)

_RETRYABLE_STATUSES = {403, 429, 500, 502, 503, 504}
_IMPERSONATIONS = ("chrome", "chrome136", "safari18_0")


class TopCVScraper(BaseScraper):
    """Scraper for topcv.vn IT jobs in Can Tho using Scrapling Fetcher + Selector."""

    source_name = "topcv"
    base_url = "https://www.topcv.vn"
    listing_path = "/tim-viec-lam-cong-nghe-thong-tin-tai-can-tho-l20cr257"

    @staticmethod
    def _clean_text(el) -> str:
        if not el:
            return ""
        return " ".join(el.get_all_text().split())

    @staticmethod
    def _strip_tracking_params(url: str) -> str:
        parts = urlsplit(url)
        return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))

    def __init__(self, settings=None) -> None:
        super().__init__(settings)
        self._use_stealthy = self.settings.topcv_stealthy

    @staticmethod
    def _response_to_html(response) -> str:
        body = getattr(response, "body", None)
        if isinstance(body, bytes):
            return body.decode(getattr(response, "encoding", None) or "utf-8", errors="ignore")
        if body:
            return str(body)
        return str(getattr(response, "html_content", "") or "")

    def _html_or_raise(self, response, url: str) -> str:
        html = self._response_to_html(response)
        head = html[:5000]
        is_challenge = (
            "Just a moment" in head
            or "cf-chl" in head
            or "Attention Required" in head
        )
        if response.status in _RETRYABLE_STATUSES or is_challenge:
            raise RuntimeError(f"TopCV blocked the request (HTTP {response.status})")
        if response.status >= 400:
            raise RuntimeError(f"HTTP {response.status} for {url}")
        if not html.strip():
            raise RuntimeError(f"Empty response for {url}")
        return html

    def _fetch_with_fetcher(self, url: str) -> str:
        last_error: Exception | None = None
        for attempt in range(3):
            impersonate = _IMPERSONATIONS[attempt % len(_IMPERSONATIONS)]
            try:
                kwargs = {
                    "impersonate": impersonate,
                    "timeout": 30,
                    "retries": 1,
                    "headers": {"Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8"},
                }
                if self.settings.topcv_proxy:
                    kwargs["proxy"] = self.settings.topcv_proxy
                response = Fetcher.get(url, **kwargs)
                return self._html_or_raise(response, url)
            except Exception as exc:  # noqa: BLE001 - retry on network/HTTP/Cloudflare errors
                last_error = exc
                if attempt < 2:
                    delay = 5 * (attempt + 1) + random.uniform(0, 1.5)
                    logger.warning(
                        "TopCV request failed (attempt %s/3): %s. Retrying in %.1fs",
                        attempt + 1,
                        exc,
                        delay,
                    )
                    time.sleep(delay)
        raise RuntimeError(str(last_error)) from last_error

    def _fetch_with_stealthy(self, url: str) -> str:
        last_error: Exception | None = None
        for attempt in range(2):
            try:
                kwargs = {
                    "headless": True,
                    "solve_cloudflare": True,
                    "timeout": 60_000,
                    # TopCV has long-lived tracking connections, so network_idle would
                    # block until the 60s timeout twice per request. DOM loaded is enough
                    # because job cards are server-rendered.
                    "network_idle": False,
                    "wait": 500,
                    "retries": 1,
                    "extra_headers": {"Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8"},
                }
                if self.settings.topcv_proxy:
                    kwargs["proxy"] = self.settings.topcv_proxy
                response = StealthyFetcher.fetch(url, **kwargs)
                return self._html_or_raise(response, url)
            except Exception as exc:  # noqa: BLE001 - retry stealth browser once
                last_error = exc
                if attempt == 0:
                    delay = 5 + random.uniform(0, 1.5)
                    logger.warning(
                        "TopCV StealthyFetcher failed (attempt %s/2): %s. Retrying in %.1fs",
                        attempt + 1,
                        exc,
                        delay,
                    )
                    time.sleep(delay)
        raise RuntimeError(str(last_error)) from last_error

    def fetch_html(self, url: str) -> str:
        """Fetch a TopCV page with Scrapling Fetcher, falling back to StealthyFetcher if blocked."""
        errors: list[str] = []

        if self.settings.topcv_stealthy or self._use_stealthy:
            try:
                html = self._fetch_with_stealthy(url)
                self._use_stealthy = True
                return html
            except Exception as exc:  # noqa: BLE001 - fall back to lightweight Fetcher
                errors.append(str(exc))
                logger.warning(
                    "TopCV StealthyFetcher failed for %s: %s. Falling back to Fetcher.",
                    url,
                    exc,
                )

        try:
            return self._fetch_with_fetcher(url)
        except Exception as exc:  # noqa: BLE001 - fall back to stealth browser
            errors.append(str(exc))
            logger.warning(
                "TopCV Fetcher failed for %s: %s. Trying StealthyFetcher fallback...",
                url,
                exc,
            )

        if not self.settings.topcv_stealthy and not self._use_stealthy:
            try:
                html = self._fetch_with_stealthy(url)
                self._use_stealthy = True
                return html
            except Exception as exc:  # noqa: BLE001
                errors.append(str(exc))
                logger.warning(
                    "TopCV StealthyFetcher fallback failed for %s: %s",
                    url,
                    exc,
                )

        raise RuntimeError(f"[{self.source_name}] Failed to fetch {url}: {'; '.join(errors)}")

    def parse_listing(self, content: str) -> list[RawJob]:
        page = self.parse_html(content)
        jobs: list[RawJob] = []
        cards = page.css(".job-item-search-result, .job-item-search, .job-item-2")
        for idx, card in enumerate(cards):
            link_el = card.css("h3.title a, .title a, h3 a").first
            if not link_el:
                continue
            href_raw = link_el.attrib.get("href")
            if not href_raw:
                continue
            href = self._strip_tracking_params(urljoin(self.base_url, str(href_raw).strip()))
            title = self._clean_text(link_el)
            if not title:
                continue

            company_el = card.css(".company-name").first or card.css(".company").first
            loc_el = card.css(".address").first or card.css(".location").first
            sal_el = card.css(".title-salary").first or card.css(".salary").first
            desc_el = card.css(".job-description").first or card.css(".description").first
            job_id = str(
                card.attrib.get("data-job-id")
                or href.rstrip("/").split("/")[-1].replace(".html", "")
                or idx
            )
            jobs.append(
                RawJob(
                    source=self.source_name,
                    source_job_id=job_id,
                    job_url=href,
                    title=title,
                    company_name=self._clean_text(company_el) or "Không rõ",
                    location_raw=self._clean_text(loc_el) or "Cần Thơ",
                    salary_raw=self._clean_text(sal_el),
                    description_text=self._clean_text(desc_el),
                    raw_payload={"url": href, "title": title},
                )
            )
        return jobs

    def polite_sleep(self) -> None:
        # TopCV aggressively rate-limits (HTTP 429); use a slightly longer pause between pages.
        delay = random.uniform(
            max(self.settings.request_delay_min, 5.0),
            max(self.settings.request_delay_max, 8.0),
        )
        time.sleep(delay)

    def fetch_jobs(self, max_pages: int = 5) -> list[RawJob]:
        all_jobs: list[RawJob] = []
        seen_ids: set[str] = set()
        listing_url = f"{self.base_url}{self.listing_path}"
        for page in range(1, max_pages + 1):
            url = f"{listing_url}?page={page}"
            html = self.fetch_html(url)
            items = self.parse_listing(html)
            new_items = [item for item in items if item.source_job_id not in seen_ids]
            if not new_items:
                break
            for item in new_items:
                seen_ids.add(item.source_job_id)
            all_jobs.extend(new_items)
            if page < max_pages:
                self.polite_sleep()
        return all_jobs
