from __future__ import annotations

import logging

import pandas as pd

from crawlit.models import RawJob
from crawlit.scrapers.base import BaseScraper

logger = logging.getLogger(__name__)


def dataframe_to_raw_jobs(df: pd.DataFrame) -> list[RawJob]:
    """Convert a python-jobspy DataFrame into RawJob records."""
    if df is None or df.empty:
        return []
    jobs: list[RawJob] = []
    for idx, row in df.iterrows():
        job_url = str(row.get("job_url") or "").strip()
        title = str(row.get("title") or "").strip()
        if not job_url or not title:
            continue
        site = str(row.get("site") or "jobspy").strip()
        job_id = str(row.get("id") or f"{site}-{idx}")
        company = str(row.get("company") or "Không rõ").strip()
        location = str(row.get("location") or "Cần Thơ").strip()
        desc = str(row.get("description") or "").strip()

        min_amt = row.get("min_amount")
        max_amt = row.get("max_amount")
        currency = str(row.get("currency") or "VND").strip()
        salary_raw = ""
        if pd.notna(min_amt) and pd.notna(max_amt):
            salary_raw = f"{int(min_amt)} - {int(max_amt)} {currency}"
        elif pd.notna(min_amt):
            salary_raw = f"Từ {int(min_amt)} {currency}"
        elif pd.notna(max_amt):
            salary_raw = f"Tới {int(max_amt)} {currency}"

        jobs.append(
            RawJob(
                source="jobspy",
                source_job_id=f"{site}:{job_id}",
                job_url=job_url,
                title=title,
                company_name=company,
                location_raw=location,
                salary_raw=salary_raw,
                description_text=desc,
                raw_payload={"site": site, "job_url": job_url, "title": title},
            )
        )
    return jobs


class JobSpyScraper(BaseScraper):
    """Scraper powered by python-jobspy (Indeed, LinkedIn, Google Jobs)."""

    source_name = "jobspy"

    def parse_listing(self, content: str) -> list[RawJob]:
        return []

    def fetch_jobs(self, max_pages: int = 5) -> list[RawJob]:
        from jobspy import scrape_jobs

        results_wanted = max(10, min(max_pages * 15, 50))
        frames: list[pd.DataFrame] = []
        for site in ("indeed", "linkedin", "google"):
            try:
                df = scrape_jobs(
                    site_name=[site],
                    search_term="IT Developer Software",
                    location="Can Tho, Vietnam",
                    results_wanted=results_wanted,
                    country_indeed="Vietnam",
                )
                if df is not None and not df.empty:
                    frames.append(df)
            except Exception as exc:
                logger.warning("[jobspy] site=%s failed: %s", site, exc)
        if not frames:
            return []
        combined = pd.concat(frames, ignore_index=True)
        return dataframe_to_raw_jobs(combined)
