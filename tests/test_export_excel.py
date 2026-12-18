from io import BytesIO

import openpyxl
import pandas as pd

from crawlit.export_excel import export_jobs_to_excel

EXPECTED_SHEETS = ["Tong_Quan", "Danh_Sach_Viec_Lam", "Thong_Ke_Ky_Nang", "Thong_Ke_Cong_Ty"]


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
