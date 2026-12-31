from io import BytesIO

import openpyxl
import pandas as pd
import pytest

from crawlit.export_excel import export_jobs_to_excel
from scripts import run_export
from scripts.run_export import build_export_bytes

EXPECTED_SHEETS = [
    "Tong_Quan",
    "Danh_Sach_Viec_Lam",
    "Thong_Ke_Ky_Nang",
    "Thong_Ke_Cong_Ty",
    "Ky_Nang_Tang_Manh",
    "Suc_Khoe_Nguon",
]


def test_export_empty_dataframe_produces_valid_4_sheets():
    data = export_jobs_to_excel(pd.DataFrame(), {"Nguồn": "Tất cả"})
    wb = openpyxl.load_workbook(BytesIO(data))
    assert wb.sheetnames == EXPECTED_SHEETS


def test_export_populated_dataframe_formats_sheets_and_counts():
    df = pd.DataFrame(
        [
            {
                "title": "Python Dev",
                "company_name": "ABC Tech",
                "district": "Ninh Kiều",
                "work_mode": "onsite",
                "role_category": "software_dev",
                "level": "junior",
                "skills": ["Python", "SQL"],
                "salary_min_vnd": 15_000_000,
                "salary_max_vnd": 20_000_000,
                "is_negotiable": False,
                "primary_source": "topcv",
                "source_urls": {"topcv": "https://topcv.vn/1"},
                "first_seen_at": "2026-12-01T00:00:00+00:00",
                "last_seen_at": "2026-12-18T00:00:00+00:00",
                "is_active": True,
            }
        ]
    )
    data = export_jobs_to_excel(df, {"Địa điểm": "Cần Thơ"})
    wb = openpyxl.load_workbook(BytesIO(data))
    assert wb.sheetnames == EXPECTED_SHEETS
    assert wb["Danh_Sach_Viec_Lam"].max_row == 2
    assert wb["Thong_Ke_Ky_Nang"].max_row == 3
    assert wb["Thong_Ke_Cong_Ty"].max_row == 2
    assert wb["Suc_Khoe_Nguon"].max_row == 6


def test_export_monthly_six_sheets_momentum_and_source_health():
    full_df = pd.DataFrame(
        [
            {
                "title": "Python Dev",
                "company_name": "Cty A",
                "company_norm": "cty a",
                "district": "Ninh Kiều",
                "work_mode": "onsite",
                "role_category": "software_dev",
                "level": "junior",
                "skills": ["Python"],
                "salary_min_vnd": 12_000_000,
                "salary_max_vnd": 16_000_000,
                "is_negotiable": False,
                "primary_source": "vieclamcantho",
                "source_urls": {"vieclamcantho": "https://a/1"},
                "first_seen_at": "2026-11-10T00:00:00+00:00",
                "last_seen_at": "2026-11-20T00:00:00+00:00",
                "is_active": False,
            },
            {
                "title": "AI Engineer 1",
                "company_name": "Cty B",
                "company_norm": "cty b",
                "district": "Ninh Kiều",
                "work_mode": "hybrid",
                "role_category": "data_ai",
                "level": "middle",
                "skills": ["AI / LLM", "Python"],
                "salary_min_vnd": 20_000_000,
                "salary_max_vnd": 30_000_000,
                "is_negotiable": False,
                "primary_source": "topdev",
                "source_urls": {"topdev": "https://b/1"},
                "first_seen_at": "2026-12-05T00:00:00+00:00",
                "last_seen_at": "2026-12-20T00:00:00+00:00",
                "is_active": True,
            },
            {
                "title": "AI Engineer 2",
                "company_name": "Cty C",
                "company_norm": "cty c",
                "district": "Cái Răng",
                "work_mode": "onsite",
                "role_category": "data_ai",
                "level": "junior",
                "skills": ["AI / LLM"],
                "salary_min_vnd": 15_000_000,
                "salary_max_vnd": 21_000_000,
                "is_negotiable": False,
                "primary_source": "topcv",
                "source_urls": {"topcv": "https://c/1"},
                "first_seen_at": "2026-12-09T00:00:00+00:00",
                "last_seen_at": "2026-12-22T00:00:00+00:00",
                "is_active": True,
            },
            {
                "title": "AI Engineer 3",
                "company_name": "Cty D",
                "company_norm": "cty d",
                "district": "Ninh Kiều",
                "work_mode": "remote",
                "role_category": "data_ai",
                "level": "middle",
                "skills": ["AI / LLM"],
                "salary_min_vnd": None,
                "salary_max_vnd": None,
                "is_negotiable": True,
                "primary_source": "vietnamworks",
                "source_urls": {"vietnamworks": "https://d/1"},
                "first_seen_at": "2026-12-12T00:00:00+00:00",
                "last_seen_at": "2026-12-28T00:00:00+00:00",
                "is_active": True,
            },
        ]
    )
    runs_df = pd.DataFrame(
        [
            {"source": "vieclamcantho", "started_at": "2026-12-10T01:00:00Z", "status": "success", "jobs_fetched": 12, "jobs_new": 4, "jobs_updated": 2},
            {"source": "topcv", "started_at": "2026-12-10T01:00:00Z", "status": "failed", "jobs_fetched": 0, "jobs_new": 0, "jobs_updated": 0},
        ]
    )

    content, count = build_export_bytes(full_df, runs_df, month="2026-12", min_jobs=3)
    assert count == 3

    wb = openpyxl.load_workbook(BytesIO(content))
    assert wb.sheetnames == EXPECTED_SHEETS
    assert wb["Danh_Sach_Viec_Lam"].max_row == 4  # header + 3 Dec jobs
    assert wb["Ky_Nang_Tang_Manh"].max_row == 2  # header + AI / LLM
    assert wb["Ky_Nang_Tang_Manh"].cell(row=2, column=1).value == "AI / LLM"
    assert wb["Ky_Nang_Tang_Manh"].cell(row=2, column=8).value == "Mới nổi"
    assert wb["Suc_Khoe_Nguon"].max_row == 6  # header + 5 core sources

    # Single-month fallback (no prior month data)
    nov_bytes, nov_count = build_export_bytes(full_df, pd.DataFrame(), month="2026-11", min_jobs=1)
    assert nov_count == 1
    wb_nov = openpyxl.load_workbook(BytesIO(nov_bytes))
    assert wb_nov["Ky_Nang_Tang_Manh"].cell(row=2, column=8).value == "Chưa có tháng trước"


def test_build_export_bytes_rejects_invalid_month():
    with pytest.raises(ValueError):
        build_export_bytes(pd.DataFrame(), pd.DataFrame(), month="2026-13")


def test_run_export_main_cli_month_writes_six_sheets(tmp_path, monkeypatch, capsys):
    class _FakeSettings:
        supabase_url = "https://example.supabase.co"
        supabase_anon_key = "anon-key"
        supabase_service_role_key = ""

    class _FakeRepo:
        def __init__(self, url, key):
            pass

        def fetch_jobs_dataframe(self):
            return pd.DataFrame(
                [
                    {
                        "title": "Python Dev",
                        "company_name": "Cty A",
                        "company_norm": "cty a",
                        "district": "Ninh Kiều",
                        "work_mode": "onsite",
                        "role_category": "software_dev",
                        "level": "junior",
                        "skills": ["Python"],
                        "salary_min_vnd": 12_000_000,
                        "salary_max_vnd": 16_000_000,
                        "is_negotiable": False,
                        "primary_source": "vieclamcantho",
                        "source_urls": {"vieclamcantho": "https://a/1"},
                        "first_seen_at": "2026-12-10T00:00:00+00:00",
                        "last_seen_at": "2026-12-20T00:00:00+00:00",
                        "is_active": True,
                    }
                ]
            )

        def fetch_crawl_runs_dataframe(self, month=None):
            return pd.DataFrame(
                [{"source": "vieclamcantho", "started_at": "2026-12-10T01:00:00Z", "status": "success", "jobs_fetched": 5}]
            )

    monkeypatch.setattr(run_export.Settings, "from_env", classmethod(lambda cls: _FakeSettings()))
    monkeypatch.setattr(run_export, "SupabaseRepository", _FakeRepo)

    out_file = tmp_path / "report_2026_12.xlsx"
    rc = run_export.main(["--month", "2026-12", "--min-jobs", "1", "--output", str(out_file)])
    assert rc == 0
    assert out_file.exists()
    assert "Exported 1 jobs" in capsys.readouterr().out

    wb = openpyxl.load_workbook(out_file)
    assert wb.sheetnames == EXPECTED_SHEETS
    overview_keys = [wb["Tong_Quan"].cell(row=r, column=1).value for r in range(1, wb["Tong_Quan"].max_row + 1)]
    assert "Tháng báo cáo" in overview_keys
    assert [wb["Ky_Nang_Tang_Manh"].cell(row=1, column=c).value for c in range(1, 9)] == [
        "Kỹ năng",
        "Nhóm",
        "Số tin tháng này",
        "Số tin tháng trước",
        "ΔN",
        "Tỷ trọng (%)",
        "Δpp",
        "Trạng thái",
    ]
    assert [wb["Suc_Khoe_Nguon"].cell(row=1, column=c).value for c in range(1, 10)] == [
        "Nguồn",
        "Số lượt chạy",
        "Thành công",
        "Thất bại",
        "Tin thu thập",
        "Tin mới",
        "Tin cập nhật",
        "Tỷ lệ thành công (%)",
        "Cảnh báo",
    ]
