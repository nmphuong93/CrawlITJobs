from __future__ import annotations

import json
import logging
import random
import time

from scrapling.fetchers import Fetcher, StealthyFetcher

from crawlit.models import RawJob
from crawlit.scrapers.base import BaseScraper

logger = logging.getLogger(__name__)

_RETRYABLE_STATUSES = {403, 429, 500, 502, 503, 504}
_IMPERSONATIONS = ("chrome", "chrome136", "safari18_0")
_BROWSER_HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8",
    "Origin": "https://topdev.vn",
    "Referer": "https://topdev.vn/",
}


class TopDevScraper(BaseScraper):
    """Scraper for TopDev public v2 jobs API (Can Tho region_ids=92)."""

    source_name = "topdev"
    api_url = "https://api.topdev.vn/td/v2/jobs"

    def __init__(self, settings=None) -> None:
        super().__init__(settings)
        self._use_stealthy = self.settings.topdev_stealthy
        self._proxy = self.settings.topdev_proxy or self.settings.topcv_proxy

    @staticmethod
    def _response_to_text(response) -> str:
        body = getattr(response, "body", None)
        if isinstance(body, bytes):
            return body.decode(getattr(response, "encoding", None) or "utf-8", errors="ignore")
        if body:
            return str(body)
        return str(getattr(response, "text", "") or "")

    def _text_or_raise(self, response, url: str) -> str:
        text = self._response_to_text(response)
        if response.status in _RETRYABLE_STATUSES:
            raise RuntimeError(f"TopDev blocked/failed the request (HTTP {response.status})")
        if response.status >= 400:
            raise RuntimeError(f"HTTP {response.status} for {url}")
        if not text.strip():
            raise RuntimeError(f"Empty response for {url}")
        return text

    def _fetch_with_fetcher(self, url: str) -> str:
        last_error: Exception | None = None
        for attempt in range(3):
            impersonate = _IMPERSONATIONS[attempt % len(_IMPERSONATIONS)]
            try:
                kwargs = {
                    "impersonate": impersonate,
                    "timeout": 30,
                    "retries": 1,
                    "headers": _BROWSER_HEADERS,
                }
                if self._proxy:
                    kwargs["proxy"] = self._proxy
                response = Fetcher.get(url, **kwargs)
                return self._text_or_raise(response, url)
            except Exception as exc:  # noqa: BLE001 - retry on network/HTTP errors
                last_error = exc
                if attempt < 2:
                    delay = 3 * (attempt + 1) + random.uniform(0, 1.5)
                    logger.warning(
                        "TopDev request failed (attempt %s/3): %s. Retrying in %.1fs",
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
                    "network_idle": False,
                    "wait": 500,
                    "retries": 1,
                    "extra_headers": _BROWSER_HEADERS,
                }
                if self._proxy:
                    kwargs["proxy"] = self._proxy
                response = StealthyFetcher.fetch(url, **kwargs)
                return self._text_or_raise(response, url)
            except Exception as exc:  # noqa: BLE001 - retry stealth browser once
                last_error = exc
                if attempt == 0:
                    delay = 5 + random.uniform(0, 1.5)
                    logger.warning(
                        "TopDev StealthyFetcher failed (attempt %s/2): %s. Retrying in %.1fs",
                        attempt + 1,
                        exc,
                        delay,
                    )
                    time.sleep(delay)
        raise RuntimeError(str(last_error)) from last_error

    def fetch_text(self, url: str) -> str:
        """Fetch a TopDev API page with Scrapling Fetcher, falling back to StealthyFetcher if blocked."""
        errors: list[str] = []

        if self.settings.topdev_stealthy or self._use_stealthy:
            try:
                text = self._fetch_with_stealthy(url)
                self._use_stealthy = True
                return text
            except Exception as exc:  # noqa: BLE001 - fall back to lightweight Fetcher
                errors.append(str(exc))
                logger.warning(
                    "TopDev StealthyFetcher failed for %s: %s. Falling back to Fetcher.",
                    url,
                    exc,
                )

        try:
            return self._fetch_with_fetcher(url)
        except Exception as exc:  # noqa: BLE001 - fall back to stealth browser
            errors.append(str(exc))
            logger.warning(
                "TopDev Fetcher failed for %s: %s. Trying StealthyFetcher fallback...",
                url,
                exc,
            )

        if not self.settings.topdev_stealthy and not self._use_stealthy:
            try:
                text = self._fetch_with_stealthy(url)
                self._use_stealthy = True
                return text
            except Exception as exc:  # noqa: BLE001
                errors.append(str(exc))
                logger.warning(
                    "TopDev StealthyFetcher fallback failed for %s: %s",
                    url,
                    exc,
                )

        raise RuntimeError(f"[{self.source_name}] Failed to fetch {url}: {'; '.join(errors)}")

    def parse_listing(self, content: str) -> list[RawJob]:
        payload = json.loads(content)
        items = payload.get("data") or []
        jobs: list[RawJob] = []
        for item in items:
            job_id = str(item.get("id") or "")
            title = str(item.get("title") or "").strip()
            job_url = str(item.get("detail_url") or "").strip()
            if not job_id or not title or not job_url:
                continue

            company_obj = item.get("company") or {}
            company_name = str(company_obj.get("display_name") or "Không rõ").strip()

            addresses_obj = item.get("addresses") or {}
            addr_list = addresses_obj.get("full_addresses") or []
            location_raw = ", ".join(str(a).strip() for a in addr_list if a) or "Cần Thơ"

            salary_obj = item.get("salary") or {}
            salary_raw = str(salary_obj.get("value") or "Thỏa thuận").strip()

            desc_parts = [
                str(item.get("skills_str") or "").strip(),
                str(item.get("job_levels_str") or "").strip(),
                str(item.get("job_types_str") or "").strip(),
            ]
            description_text = " | ".join(p for p in desc_parts if p)

            jobs.append(
                RawJob(
                    source=self.source_name,
                    source_job_id=job_id,
                    job_url=job_url,
                    title=title,
                    company_name=company_name,
                    location_raw=location_raw,
                    salary_raw=salary_raw,
                    description_text=description_text,
                    raw_payload=item,
                )
            )
        return jobs

    def fetch_jobs(self, max_pages: int = 5) -> list[RawJob]:
        all_jobs: list[RawJob] = []
        seen_ids: set[str] = set()
        fields = "id,title,salary,company,addresses,skills_str,detail_url,job_types_str,job_levels_str"
        for page in range(1, max_pages + 1):
            url = f"{self.api_url}?fields[job]={fields}&locale=vi_VN&page={page}&region_ids=92"
            text = self.fetch_text(url)
            items = self.parse_listing(text)
            if not items:
                break
            new_items = [item for item in items if item.source_job_id not in seen_ids]
            if not new_items:
                break
            seen_ids.update(item.source_job_id for item in new_items)
            all_jobs.extend(new_items)
            if page < max_pages:
                self.polite_sleep()
        return all_jobs
