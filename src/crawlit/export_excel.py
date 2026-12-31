from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
from typing import Any

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
import pandas as pd

from crawlit.processing.analytics import (
    compute_monthly_kpis,
    compute_skill_momentum,
    summarize_source_health,
)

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
    *,
    month: str | None = None,
    full_df: pd.DataFrame | None = None,
    runs_df: pd.DataFrame | None = None,
    min_jobs: int = 3,
) -> bytes:
    """Export normalized jobs DataFrame to a 6-sheet formatted Excel workbook."""
    wb = openpyxl.Workbook()
    base_df = full_df if full_df is not None else df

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
    if month:
        mk = compute_monthly_kpis(base_df, month)
        overview_rows.extend(
            [
                ("Tháng báo cáo", month),
                ("Tin mới trong tháng", mk["new_jobs"]),
                ("Biến động tin mới (MoM)", mk["new_jobs_delta"] if mk["has_prev_data"] else "N/A"),
                ("Tin đang mở trong tháng", mk["active_jobs"]),
                (
                    "Biến động lương trung vị (MoM)",
                    mk["median_salary_delta_vnd"] if mk["median_salary_delta_vnd"] is not None else "N/A",
                ),
            ]
        )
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

    # Sheet 5: Ky_Nang_Tang_Manh
    ws_momentum = wb.create_sheet("Ky_Nang_Tang_Manh")
    ws_momentum.append(
        ["Kỹ năng", "Nhóm", "Số tin tháng này", "Số tin tháng trước", "ΔN", "Tỷ trọng (%)", "Δpp", "Trạng thái"]
    )
    if month:
        mom_df = compute_skill_momentum(base_df, month, min_jobs=min_jobs)
        for _, r in mom_df.iterrows():
            ws_momentum.append(
                [
                    r["skill"],
                    r["group"],
                    int(r["current_count"]),
                    int(r["prev_count"]) if pd.notna(r["prev_count"]) else "N/A",
                    int(r["delta_n"]) if pd.notna(r["delta_n"]) else "N/A",
                    float(r["share_pct"]),
                    float(r["delta_pp"]) if pd.notna(r["delta_pp"]) else "N/A",
                    r["status"],
                ]
            )
    _style_sheet(ws_momentum)

    # Sheet 6: Suc_Khoe_Nguon
    ws_health = wb.create_sheet("Suc_Khoe_Nguon")
    ws_health.append(
        [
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
    )
    health_df = summarize_source_health(runs_df if runs_df is not None else pd.DataFrame(), month=month)
    for _, r in health_df.iterrows():
        ws_health.append(
            [
                r["source"],
                int(r["runs_total"]),
                int(r["runs_success"]),
                int(r["runs_failed"]),
                int(r["jobs_fetched"]),
                int(r["jobs_new"]),
                int(r["jobs_updated"]),
                float(r["success_rate_pct"]),
                r["warning"],
            ]
        )
    _style_sheet(ws_health)

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
