from __future__ import annotations

from urllib.parse import urljoin

from bs4 import BeautifulSoup

from crawlit.models import RawJob
from crawlit.scrapers.base import BaseScraper


class ViecLamCanThoScraper(BaseScraper):
    """Scraper for vieclamcantho.com.vn."""

    source_name = "vieclamcantho"
    base_url = "https://vieclamcantho.com.vn"

    def parse_listing(self, content: str) -> list[RawJob]:
        soup = BeautifulSoup(content, "html.parser")
        jobs: list[RawJob] = []
        cards = soup.select(".boxItemContent, .job-item, .list-job-item, article.job")
        for idx, card in enumerate(cards):
            link_el = card.select_one("h3.boxItemName a, .job-title a, h3 a, a.job-link")
            if not link_el or not link_el.get("href"):
                continue
            href = urljoin(self.base_url, str(link_el["href"]).strip())
            title = link_el.get_text(" ", strip=True)
            company_el = card.select_one(".boxItemInfo a:not(h3 a), .company-name, .job-company")
            loc_el = card.select_one(".boxItemAddress, .job-location, .location")
            sal_el = card.select_one(".boxItemSalary, .job-salary, .salary")
            desc_el = card.select_one(".job-desc, .description")

            # Fallback text parsing for live boxItemContent layout
            company_name = company_el.get_text(" ", strip=True) if company_el else "Không rõ"
            location_raw = loc_el.get_text(" ", strip=True) if loc_el else "Cần Thơ"
            salary_raw = sal_el.get_text(" ", strip=True) if sal_el else ""
            if "boxItemContent" in (card.get("class") or []) and not salary_raw:
                parts = [p.strip() for p in card.get_text(" | ", strip=True).split(" | ") if p.strip()]
                if len(parts) >= 3:
                    salary_raw = parts[2]
                if len(parts) >= 4:
                    location_raw = parts[3]

            job_id = str(card.get("data-job-id") or href.rstrip("/").split("/")[-1].replace(".html", "") or idx)
            jobs.append(
                RawJob(
                    source=self.source_name,
                    source_job_id=job_id,
                    job_url=href,
                    title=title,
                    company_name=company_name,
                    location_raw=location_raw,
                    salary_raw=salary_raw,
                    description_text=desc_el.get_text(" ", strip=True) if desc_el else "",
                    raw_payload={"url": href, "title": title},
                )
            )
        return jobs

    def parse_detail(self, content: str) -> str:
        """Extract full job description and requirements from a vieclamcantho detail page."""
        soup = BeautifulSoup(content, "html.parser")
        sections = [el.get_text(" ", strip=True) for el in soup.select("div.job-description")]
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
