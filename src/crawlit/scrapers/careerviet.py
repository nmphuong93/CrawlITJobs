from __future__ import annotations

from urllib.parse import urljoin

from crawlit.models import RawJob
from crawlit.scrapers.base import BaseScraper


class CareerVietScraper(BaseScraper):
    """Scraper for careerviet.vn IT jobs in Can Tho using Scrapling Selector."""

    source_name = "careerviet"
    base_url = "https://careerviet.vn"

    def parse_listing(self, content: str) -> list[RawJob]:
        page = self.parse_html(content)
        jobs: list[RawJob] = []
        for idx, card in enumerate(page.css(".job-item, .campaign-job-card__info")):
            link_el = card.css("a.job_link, .campaign-job-card__title a, h2 a").first
            if not link_el:
                continue
            href_raw = link_el.attrib.get("href")
            if not href_raw:
                continue
            href = urljoin(self.base_url, str(href_raw).strip())
            title = " ".join(link_el.get_all_text().split())
            company_el = card.css(".company-name, .campaign-job-card__company").first
            loc_el = card.css(".location").first
            sal_el = card.css(".salary").first
            desc_el = card.css(".caption, .description").first
            job_id = str(
                card.attrib.get("id")
                or card.attrib.get("data-id")
                or href.rstrip("/").split("/")[-1]
                or idx
            )
            jobs.append(
                RawJob(
                    source=self.source_name,
                    source_job_id=job_id,
                    job_url=href,
                    title=title,
                    company_name=" ".join(company_el.get_all_text().split()) if company_el else "Không rõ",
                    location_raw=" ".join(loc_el.get_all_text().split()) if loc_el else "Cần Thơ",
                    salary_raw=" ".join(sal_el.get_all_text().split()) if sal_el else "",
                    description_text=" ".join(desc_el.get_all_text().split()) if desc_el else "",
                    raw_payload={"url": href, "title": title},
                )
            )
        return jobs

    def fetch_jobs(self, max_pages: int = 5) -> list[RawJob]:
        all_jobs: list[RawJob] = []
        seen_ids: set[str] = set()
        for page in range(1, max_pages + 1):
            url = f"{self.base_url}/viec-lam/cntt-phan-mem-tai-can-tho-c1l65-trang-{page}-vi.html"
            html = self.get_text(url)
            items = self.parse_listing(html)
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
