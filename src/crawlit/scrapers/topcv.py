from __future__ import annotations

from urllib.parse import urljoin

from bs4 import BeautifulSoup

from crawlit.models import RawJob
from crawlit.scrapers.base import BaseScraper


class TopCVScraper(BaseScraper):
    """Scraper for topcv.vn IT jobs in Can Tho."""

    source_name = "topcv"
    base_url = "https://www.topcv.vn"

    def parse_listing(self, content: str) -> list[RawJob]:
        soup = BeautifulSoup(content, "html.parser")
        jobs: list[RawJob] = []
        for idx, card in enumerate(soup.select(".job-item-search, .job-item-2")):
            link_el = card.select_one("h3.title a, .title a")
            if not link_el or not link_el.get("href"):
                continue
            href = urljoin(self.base_url, str(link_el["href"]).strip())
            title = link_el.get_text(" ", strip=True)
            company_el = card.select_one(".company-name, .company")
            loc_el = card.select_one(".address, .location")
            sal_el = card.select_one(".title-salary, .salary")
            desc_el = card.select_one(".job-description, .description")
            job_id = str(card.get("data-job-id") or href.rstrip("/").split("/")[-1] or idx)
            jobs.append(
                RawJob(
                    source=self.source_name,
                    source_job_id=job_id,
                    job_url=href,
                    title=title,
                    company_name=company_el.get_text(" ", strip=True) if company_el else "Không rõ",
                    location_raw=loc_el.get_text(" ", strip=True) if loc_el else "Cần Thơ",
                    salary_raw=sal_el.get_text(" ", strip=True) if sal_el else "",
                    description_text=desc_el.get_text(" ", strip=True) if desc_el else "",
                    raw_payload={"url": href, "title": title},
                )
            )
        return jobs

    def fetch_jobs(self, max_pages: int = 5) -> list[RawJob]:
        all_jobs: list[RawJob] = []
        for page in range(1, max_pages + 1):
            url = f"{self.base_url}/tim-viec-lam-it-phan-mem-tai-can-tho-kl65c257?page={page}"
            html = self.get_text(url)
            items = self.parse_listing(html)
            if not items:
                break
            all_jobs.extend(items)
            if page < max_pages:
                self.polite_sleep()
        return all_jobs
