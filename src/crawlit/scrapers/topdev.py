from __future__ import annotations

import json

from crawlit.models import RawJob
from crawlit.scrapers.base import BaseScraper


class TopDevScraper(BaseScraper):
    """Scraper for TopDev public v2 jobs API (Can Tho region_ids=92)."""

    source_name = "topdev"
    api_url = "https://api.topdev.vn/td/v2/jobs"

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
        fields = "id,title,salary,company,addresses,skills_str,detail_url,job_types_str,job_levels_str"
        for page in range(1, max_pages + 1):
            url = f"{self.api_url}?fields[job]={fields}&locale=vi_VN&page={page}&region_ids=92"
            text = self.get_text(url)
            items = self.parse_listing(text)
            if not items:
                break
            all_jobs.extend(items)
            if page < max_pages:
                self.polite_sleep()
        return all_jobs
