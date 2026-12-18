from crawlit.models import RawJob
from crawlit.pipeline import run_crawl_pipeline


class _FailingScraper:
    source_name = "broken_source"

    def fetch_jobs(self, max_pages: int = 5):
        raise RuntimeError("HTTP 403 Forbidden")


class _TopCVFakeScraper:
    source_name = "topcv"

    def fetch_jobs(self, max_pages: int = 5):
        return [
            RawJob(
                source="topcv",
                source_job_id="101",
                job_url="https://topcv.vn/101",
                title="Python Developer",
                company_name="Cần Thơ Tech",
                location_raw="Ninh Kiều, Cần Thơ",
                salary_raw="15 - 20 triệu",
                description_text="Python, FastAPI, PostgreSQL",
                raw_payload={},
            )
        ]


class _VLCFakeScraper:
    source_name = "vieclamcantho"

    def fetch_jobs(self, max_pages: int = 5):
        return [
            RawJob(
                source="vieclamcantho",
                source_job_id="202",
                job_url="https://vieclamcantho.com.vn/202",
                title="Python Developer",
                company_name="Công ty TNHH Cần Thơ Tech",
                location_raw="Ninh Kiều, Cần Thơ",
                salary_raw="15 - 20 triệu",
                description_text="Python, FastAPI, PostgreSQL",
                raw_payload={},
            )
        ]


class _MemoryRepo:
    def __init__(self):
        self.runs = {}
        self.jobs = {}
        self.stale_called = False

    def start_run(self, source: str) -> str:
        rid = f"run-{source}"
        self.runs[rid] = {"source": source, "status": "running"}
        return rid

    def finish_run(self, run_id: str, result) -> None:
        self.runs[run_id] = result

    def upsert_raw_jobs(self, run_id: str, jobs) -> None:
        pass

    def upsert_normalized_jobs(self, jobs):
        new_c, upd_c = 0, 0
        for j in jobs:
            if j.dedupe_hash in self.jobs:
                existing = self.jobs[j.dedupe_hash]
                existing.source_urls.update(j.source_urls)
                upd_c += 1
            else:
                self.jobs[j.dedupe_hash] = j
                new_c += 1
        return new_c, upd_c

    def mark_stale_jobs_inactive(self, stale_days: int) -> int:
        self.stale_called = True
        return 0


def test_pipeline_isolates_failing_source_and_merges_cross_board_duplicates():
    repo = _MemoryRepo()
    results = run_crawl_pipeline(
        [_FailingScraper(), _TopCVFakeScraper(), _VLCFakeScraper()],
        repo,
        stale_days=7,
    )
    assert len(results) == 3
    assert results[0].status == "failed"
    assert "403" in (results[0].error_message or "")
    assert results[1].status == "success"
    assert results[1].jobs_new == 1
    assert results[2].status == "success"
    assert results[2].jobs_updated == 1
    assert len(repo.jobs) == 1
    merged_job = next(iter(repo.jobs.values()))
    assert set(merged_job.source_urls.keys()) == {"topcv", "vieclamcantho"}
    assert repo.stale_called is True
