from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
from typing import Any

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
import pandas as pd

_HEADER_FILL = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
_HEADER_FONT = Font(color="FFFFFF", bold=True)
_LINK_FONT = Font(color="0563C1", underline="single")
_VND_FORMAT = "#,##0"


def _midpoint_salary(row: pd.Series) -> float | None:
    s_min = row.get("salary_min_vnd")
    s_max = row.get("salary_max_vnd")
    has_min = pd.notna(s_min)
    has_max = pd.notna(s_max)
    if has_min and has_max:
        return (float(s_min) + float(s_max)) / 2.0
    if has_min:
        return float(s_min)
    if has_max:
        return float(s_max)
    return None


def _extract_primary_url(row: pd.Series) -> str:
    urls = row.get("source_urls")
    primary = row.get("primary_source")
    if isinstance(urls, dict) and urls:
        if primary and primary in urls:
            return str(urls[primary])
        return str(next(iter(urls.values())))
    return ""


def _style_sheet(ws: openpyxl.worksheet.worksheet.Worksheet, vnd_cols: set[int] | None = None) -> None:
    ws.freeze_panes = "A2"
    for cell in ws[1]:
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")

    vnd_cols = vnd_cols or set()
    for col_idx in range(1, ws.max_column + 1):
        max_len = 0
        col_letter = get_column_letter(col_idx)
        for row_idx in range(1, ws.max_row + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            if row_idx > 1 and col_idx in vnd_cols and isinstance(cell.value, (int, float)):
                cell.number_format = _VND_FORMAT
            val_str = str(cell.value or "")
            if len(val_str) > max_len:
                max_len = len(val_str)
        ws.column_dimensions[col_letter].width = min(max(max_len + 4, 12), 45)


def export_jobs_to_excel(
    df: pd.DataFrame,
    filters_summary: dict[str, str] | None = None,
) -> bytes:
    """Export normalized jobs DataFrame to a 4-sheet formatted Excel workbook."""
    wb = openpyxl.Workbook()

    # Sheet 1: Tong_Quan
    ws_overview = wb.active
    ws_overview.title = "Tong_Quan"
    ws_overview.append(["Chỉ số / Thông tin", "Giá trị"])

    total_jobs = len(df)
    active_jobs = int(df["is_active"].fillna(False).sum()) if total_jobs and "is_active" in df else 0
    companies = int(df["company_name"].nunique()) if total_jobs and "company_name" in df else 0

    mids: list[float] = []
    disclosed = 0
    if total_jobs:
        for _, row in df.iterrows():
            m = _midpoint_salary(row)
            if m is not None:
                mids.append(m)
            if not bool(row.get("is_negotiable", True)) and m is not None:
                disclosed += 1
    median_vnd = int(pd.Series(mids).median()) if mids else None
    disclosed_pct = round(100.0 * disclosed / total_jobs, 1) if total_jobs else 0.0

    overview_rows: list[tuple[str, Any]] = [
        ("Thời gian xuất (UTC)", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")),
        ("Tổng số tin trong báo cáo", total_jobs),
        ("Tin đang tuyển (is_active)", active_jobs),
        ("Số doanh nghiệp", companies),
        ("Lương trung vị (VND/tháng)", median_vnd if median_vnd is not None else "Không có dữ liệu"),
        ("Tỷ lệ tin công khai lương (%)", disclosed_pct),
    ]
    if filters_summary:
        for k, v in filters_summary.items():
            overview_rows.append((f"Bộ lọc — {k}", v))
    for k, v in overview_rows:
        ws_overview.append([k, v])
    _style_sheet(ws_overview, vnd_cols={2})

    # Sheet 2: Danh_Sach_Viec_Lam
    ws_jobs = wb.create_sheet("Danh_Sach_Viec_Lam")
    job_headers = [
        "Tiêu đề",
        "Công ty",
        "Quận/Huyện",
        "Hình thức",
        "Nhóm vị trí",
        "Cấp bậc",
        "Kỹ năng",
        "Lương tối thiểu (VND)",
        "Lương tối đa (VND)",
        "Thỏa thuận",
        "Nguồn chính",
        "Link tin gốc",
        "Ngày phát hiện",
        "Cập nhật cuối",
        "Đang tuyển",
    ]
    ws_jobs.append(job_headers)

    if total_jobs:
        for _, row in df.iterrows():
            skills = row.get("skills")
            skills_str = ", ".join(skills) if isinstance(skills, list) else str(skills or "")
            url = _extract_primary_url(row)
            ws_jobs.append(
                [
                    row.get("title", ""),
                    row.get("company_name", ""),
                    row.get("district") or "",
                    row.get("work_mode", ""),
                    row.get("role_category", ""),
                    row.get("level", ""),
                    skills_str,
                    int(row["salary_min_vnd"]) if pd.notna(row.get("salary_min_vnd")) else None,
                    int(row["salary_max_vnd"]) if pd.notna(row.get("salary_max_vnd")) else None,
                    "Có" if bool(row.get("is_negotiable", True)) else "Không",
                    row.get("primary_source", ""),
                    url,
                    str(row.get("first_seen_at") or "")[:10],
                    str(row.get("last_seen_at") or "")[:10],
                    "Đang tuyển" if bool(row.get("is_active", True)) else "Đã đóng",
                ]
            )
            if url:
                link_cell = ws_jobs.cell(row=ws_jobs.max_row, column=12)
                link_cell.hyperlink = url
                link_cell.font = _LINK_FONT
    _style_sheet(ws_jobs, vnd_cols={8, 9})

    # Sheet 3: Thong_Ke_Ky_Nang
    ws_skills = wb.create_sheet("Thong_Ke_Ky_Nang")
    ws_skills.append(["Kỹ năng", "Số tin tuyển", "Tỷ lệ (%)", "Lương trung vị (VND)"])
    if total_jobs and "skills" in df:
        skill_records: list[tuple[str, float | None]] = []
        for _, row in df.iterrows():
            skills = row.get("skills")
            if not isinstance(skills, list):
                continue
            mid = _midpoint_salary(row)
            for sk in skills:
                skill_records.append((sk, mid))
        if skill_records:
            sk_df = pd.DataFrame(skill_records, columns=["skill", "mid"])
            grouped = (
                sk_df.groupby("skill", as_index=False)
                .agg(job_count=("skill", "count"), median_sal=("mid", "median"))
                .sort_values("job_count", ascending=False)
            )
            for _, r in grouped.iterrows():
                pct = round(100.0 * int(r["job_count"]) / total_jobs, 1)
                med = int(r["median_sal"]) if pd.notna(r["median_sal"]) else None
                ws_skills.append([r["skill"], int(r["job_count"]), pct, med])
    _style_sheet(ws_skills, vnd_cols={4})

    # Sheet 4: Thong_Ke_Cong_Ty
    ws_companies = wb.create_sheet("Thong_Ke_Cong_Ty")
    ws_companies.append(["Doanh nghiệp", "Số vị trí", "Nhóm vị trí", "Lương trung vị (VND)"])
    if total_jobs and "company_name" in df:
        comp_rows: list[tuple[str, str, float | None]] = []
        for _, row in df.iterrows():
            comp_rows.append(
                (
                    str(row.get("company_name") or "Không rõ"),
                    str(row.get("role_category") or ""),
                    _midpoint_salary(row),
                )
            )
        c_df = pd.DataFrame(comp_rows, columns=["company", "role", "mid"])
        grouped_c = (
            c_df.groupby("company", as_index=False)
            .agg(
                job_count=("company", "count"),
                roles=("role", lambda s: ", ".join(sorted(set(x for x in s if x)))),
                median_sal=("mid", "median"),
            )
            .sort_values("job_count", ascending=False)
        )
        for _, r in grouped_c.iterrows():
            med = int(r["median_sal"]) if pd.notna(r["median_sal"]) else None
            ws_companies.append([r["company"], int(r["job_count"]), r["roles"], med])
    _style_sheet(ws_companies, vnd_cols={4})

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
