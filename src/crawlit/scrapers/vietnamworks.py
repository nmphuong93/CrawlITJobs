from __future__ import annotations

import json

from crawlit.models import RawJob
from crawlit.scrapers.base import BaseScraper


class VietnamWorksScraper(BaseScraper):
    """Scraper for VietnamWorks search API."""

    source_name = "vietnamworks"
    api_url = "https://ms.vietnamworks.com/job-search/v1.0/search"

    def parse_listing(self, content: str) -> list[RawJob]:
        payload = json.loads(content)
        items = payload.get("data") or []
        jobs: list[RawJob] = []
        for item in items:
            job_id = str(item.get("jobId") or "")
            title = str(item.get("jobTitle") or "").strip()
            job_url = str(item.get("jobUrl") or "").strip()
            if not job_id or not title or not job_url:
                continue
            locs = item.get("workingLocations") or []
            loc_parts = [
                str(loc.get("address") or loc.get("cityNameVI") or "").strip()
                for loc in locs
                if isinstance(loc, dict)
            ]
            location_raw = ", ".join(p for p in loc_parts if p) or "Cần Thơ"
            jobs.append(
                RawJob(
                    source=self.source_name,
                    source_job_id=job_id,
                    job_url=job_url,
                    title=title,
                    company_name=str(item.get("companyName") or "Không rõ").strip(),
                    location_raw=location_raw,
                    salary_raw=str(item.get("prettySalary") or "").strip(),
                    description_text=str(item.get("jobDescription") or "").strip(),
                    raw_payload=item,
                )
            )
        return jobs

    def fetch_jobs(self, max_pages: int = 5) -> list[RawJob]:
        all_jobs: list[RawJob] = []
        headers = {
            "Content-Type": "application/json",
            "Origin": "https://www.vietnamworks.com",
            "Referer": "https://www.vietnamworks.com/",
        }
        for page in range(max_pages):
            body = {
                "userId": 0,
                "query": "",
                "filter": [
                    {"field": "workingLocations.cityId", "value": "15"},
                ],
                "ranges": [],
                "order": [],
                "hitsPerPage": 50,
                "page": page,
            }
            text = self.post_json_text(self.api_url, json_body=body, headers=headers)
            items = self.parse_listing(text)
            if not items:
                break
            all_jobs.extend(items)
            if page < max_pages - 1:
                self.polite_sleep()
        return all_jobs
