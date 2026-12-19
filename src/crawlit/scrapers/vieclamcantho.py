from __future__ import annotations

import re
from urllib.parse import urljoin

from crawlit.models import RawJob
from crawlit.scrapers.base import BaseScraper


class ViecLamCanThoScraper(BaseScraper):
    """Scraper for vieclamcantho.com.vn using Scrapling Selector."""

    source_name = "vieclamcantho"
    base_url = "https://vieclamcantho.com.vn"

    def parse_listing(self, content: str) -> list[RawJob]:
        page = self.parse_html(content)
        jobs: list[RawJob] = []
        cards = page.css(".boxItemContent, .job-item, .list-job-item, article.job")
        for idx, card in enumerate(cards):
            link_el = card.css("h3.boxItemName a, .job-title a, h3 a, a.job-link").first
            if not link_el:
                continue
            href_raw = link_el.attrib.get("href")
            if not href_raw:
                continue
            href = urljoin(self.base_url, str(href_raw).strip())
            title = " ".join(link_el.get_all_text().split())

            company_el = card.css(".company-name, .job-company").first
            if not company_el:
                # In .boxItemContent, the second <a> inside .boxItemInfo is the company link
                info_links = card.css(".boxItemInfo a")
                company_el = info_links[1] if len(info_links) > 1 else None

            loc_el = card.css(".boxItemAddress, .job-location, .location").first
            sal_el = card.css(".boxItemSalary, .job-salary, .salary").first
            desc_el = card.css(".job-desc, .description").first

            company_name = " ".join(company_el.get_all_text().split()) if company_el else "Không rõ"
            location_raw = " ".join(loc_el.get_all_text().split()) if loc_el else "Cần Thơ"
            salary_raw = " ".join(sal_el.get_all_text().split()) if sal_el else ""

            if "boxItemContent" in str(card.attrib.get("class", "")) and not salary_raw:
                raw_lines = [p.strip() for p in re.split(r"[\r\n]+", card.get_all_text()) if p.strip()]
                if len(raw_lines) >= 3:
                    salary_raw = raw_lines[2]
                if len(raw_lines) >= 4:
                    location_raw = raw_lines[3]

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
                    company_name=company_name,
                    location_raw=location_raw,
                    salary_raw=salary_raw,
                    description_text=" ".join(desc_el.get_all_text().split()) if desc_el else "",
                    raw_payload={"url": href, "title": title},
                )
            )
        return jobs

    def parse_detail(self, content: str) -> str:
        """Extract full job description and requirements from a vieclamcantho detail page."""
        page = self.parse_html(content)
        sections = [" ".join(el.get_all_text().split()) for el in page.css("div.job-description")]
        return "\n".join(s for s in sections if s)

    def fetch_jobs(self, max_pages: int = 5, fetch_details: bool = True) -> list[RawJob]:
        all_jobs: list[RawJob] = []
        for page in range(1, max_pages + 1):
            url = f"{self.base_url}/viec-lam-it-infrastructure-and-operations?ts=1&cate=a257&page={page}"
            html = self.get_text(url)
            items = self.parse_listing(html)
            if not items:
                break
            all_jobs.extend(items)
            if page < max_pages:
                self.polite_sleep()

        if fetch_details:
            for job in all_jobs:
                try:
                    detail_html = self.get_text(job.job_url)
                    detail_text = self.parse_detail(detail_html)
                    if detail_text:
                        job.description_text = detail_text
                    self.polite_sleep()
                except Exception:
                    continue
        return all_jobs
