from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field


WorkMode = Literal["onsite", "hybrid", "remote"]


class RawJob(BaseModel):
    """Raw job listing scraped from a single job board."""

    source: str
    source_job_id: str
    job_url: str
    title: str
    company_name: str
    location_raw: str = ""
    salary_raw: str = ""
    description_text: str = ""
    posted_at: date | None = None
    deadline_at: date | None = None
    raw_payload: dict[str, Any] = Field(default_factory=dict)


class NormalizedJob(BaseModel):
    """Cleaned, enriched, and deduplicated job record."""

    dedupe_hash: str
    title: str
    title_norm: str
    company_name: str
    company_norm: str
    district: str | None = None
    location_raw: str = ""
    work_mode: WorkMode
    role_category: str
    level: str
    skills: list[str] = Field(default_factory=list)
    exp_years_min: float | None = None
    salary_raw: str = ""
    salary_min_vnd: int | None = None
    salary_max_vnd: int | None = None
    is_negotiable: bool = True
    primary_source: str
    source_urls: dict[str, str] = Field(default_factory=dict)
    description_text: str = ""
    posted_at: date | None = None
    deadline_at: date | None = None


class CrawlRunResult(BaseModel):
    """Summary of one source execution within a crawl pipeline run."""

    source: str
    status: Literal["success", "failed"]
    jobs_fetched: int = 0
    jobs_new: int = 0
    jobs_updated: int = 0
    error_message: str | None = None
