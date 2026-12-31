from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st

_SRC_DIR = str(Path(__file__).resolve().parent.parent / "src")
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from crawlit.config import Settings
from crawlit.db import SupabaseRepository
from crawlit.export_excel import export_jobs_to_excel
from crawlit.processing.analytics import (
    available_months,
    compute_district_distribution,
    compute_monthly_kpis,
    compute_salary_by_role_level,
    compute_skill_momentum,
    filter_jobs_by_month,
    midpoint_salary_series,
    summarize_source_health,
)
from crawlit.processing.enricher import SKILL_GROUP_ORDER


def _get_secret(key: str, default: str = "") -> str:
    try:
        return str(st.secrets.get(key, default))
    except Exception:
        return default


@st.cache_data(ttl=300)
def load_jobs_data() -> pd.DataFrame:
    """Load normalized jobs from Supabase using anon key (or Streamlit secrets)."""
    settings = Settings.from_env()
    url = settings.supabase_url or _get_secret("SUPABASE_URL", "")
    key = settings.supabase_anon_key or _get_secret("SUPABASE_ANON_KEY", "")
    if not url or not key:
        return pd.DataFrame()
    try:
        repo = SupabaseRepository(url=str(url), key=str(key))
        return repo.fetch_jobs_dataframe()
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=300)
def load_crawl_runs_data() -> pd.DataFrame:
    """Load crawl_runs logs from Supabase using anon key (or Streamlit secrets)."""
    settings = Settings.from_env()
    url = settings.supabase_url or _get_secret("SUPABASE_URL", "")
    key = settings.supabase_anon_key or _get_secret("SUPABASE_ANON_KEY", "")
    if not url or not key:
        return pd.DataFrame()
    try:
        repo = SupabaseRepository(url=str(url), key=str(key))
        return repo.fetch_crawl_runs_dataframe()
    except Exception:
        return pd.DataFrame()


def _midpoint_series(df: pd.DataFrame) -> pd.Series:
    return midpoint_salary_series(df)


def compute_kpis(df: pd.DataFrame) -> dict[str, Any]:
    """Compute top-level KPI metrics safely even on an empty DataFrame."""
    if df.empty:
        return {
            "total_active": 0,
            "new_7d": 0,
            "new_30d": 0,
            "active_companies": 0,
            "median_salary_vnd": None,
            "disclosed_salary_pct": 0.0,
        }

    now = datetime.now(timezone.utc)
    first_seen_col = (
        df["first_seen_at"]
        if "first_seen_at" in df
        else pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns, UTC]")
    )
    first_seen = pd.to_datetime(first_seen_col, errors="coerce", utc=True)
    is_active = df["is_active"].fillna(False).astype(bool) if "is_active" in df else pd.Series([True] * len(df))

    mids = midpoint_salary_series(df).dropna()
    median_salary = int(mids.median()) if not mids.empty else None
    is_neg = df["is_negotiable"].fillna(True).astype(bool) if "is_negotiable" in df else pd.Series([True] * len(df))
    has_sal = midpoint_salary_series(df).notna()
    disclosed_count = int((~is_neg & has_sal).sum())

    return {
        "total_active": int(is_active.sum()),
        "new_7d": int((first_seen >= now - timedelta(days=7)).sum()),
        "new_30d": int((first_seen >= now - timedelta(days=30)).sum()),
        "active_companies": int(df.loc[is_active, "company_norm"].nunique()) if "company_norm" in df else 0,
        "median_salary_vnd": median_salary,
        "disclosed_salary_pct": round(100.0 * disclosed_count / len(df), 1),
    }


def _apply_filters(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, str], str]:
    """Apply sidebar filters. Returns (view_df, base_filtered_for_mom, summary, selected_month)."""
    if df.empty:
        return df, df, {"Trạng thái": "Chưa có dữ liệu"}, "Tất cả"

    st.sidebar.header("Bộ lọc")
    filtered = df.copy()
    summary: dict[str, str] = {}

    months = available_months(df)
    month_options = ["Tất cả"] + months
    default_idx = 1 if months else 0
    selected_month = st.sidebar.selectbox("Tháng báo cáo", month_options, index=default_idx)
    summary["Tháng báo cáo"] = selected_month

    status_opt = "Tất cả"
    if selected_month == "Tất cả":
        status_opt = st.sidebar.selectbox("Trạng thái tin", ["Đang tuyển", "Tất cả", "Đã đóng"])
        summary["Trạng thái"] = status_opt

    # Work mode
    modes = sorted(filtered["work_mode"].dropna().unique().tolist()) if "work_mode" in filtered else []
    sel_modes = st.sidebar.multiselect("Hình thức làm việc", modes, default=modes)
    if sel_modes and "work_mode" in filtered:
        filtered = filtered[filtered["work_mode"].isin(sel_modes)]
    summary["Hình thức"] = ", ".join(sel_modes) if sel_modes else "Tất cả"

    # Role category
    roles = sorted(filtered["role_category"].dropna().unique().tolist()) if "role_category" in filtered else []
    sel_roles = st.sidebar.multiselect("Nhóm vị trí", roles, default=roles)
    if sel_roles and "role_category" in filtered:
        filtered = filtered[filtered["role_category"].isin(sel_roles)]
    summary["Nhóm vị trí"] = ", ".join(sel_roles) if sel_roles else "Tất cả"

    # Level
    levels = sorted(filtered["level"].dropna().unique().tolist()) if "level" in filtered else []
    sel_levels = st.sidebar.multiselect("Cấp bậc", levels, default=levels)
    if sel_levels and "level" in filtered:
        filtered = filtered[filtered["level"].isin(sel_levels)]

    # Source
    sources = sorted(filtered["primary_source"].dropna().unique().tolist()) if "primary_source" in filtered else []
    sel_sources = st.sidebar.multiselect("Nguồn dữ liệu", sources, default=sources)
    if sel_sources and "primary_source" in filtered:
        filtered = filtered[filtered["primary_source"].isin(sel_sources)]

    # Keyword search
    kw = st.sidebar.text_input("Tìm từ khóa (tiêu đề / công ty)")
    if kw.strip():
        q = kw.strip().lower()
        filtered = filtered[
            filtered["title"].str.lower().str.contains(q, na=False, regex=False)
            | filtered["company_name"].str.lower().str.contains(q, na=False, regex=False)
        ]
        summary["Từ khóa"] = kw.strip()

    base_filtered = filtered
    if selected_month != "Tất cả":
        view_df, _active_df = filter_jobs_by_month(base_filtered, selected_month)
    else:
        view_df = base_filtered.copy()
        if status_opt == "Đang tuyển" and "is_active" in view_df:
            view_df = view_df[view_df["is_active"] == True]  # noqa: E712
        elif status_opt == "Đã đóng" and "is_active" in view_df:
            view_df = view_df[view_df["is_active"] == False]  # noqa: E712

    return view_df, base_filtered, summary, selected_month


def _fmt_delta_int(val: int | None, suffix: str = "") -> str | None:
    if val is None:
        return None
    return f"{val:+d}{suffix}"


def _render_monthly_kpis(base_filtered: pd.DataFrame, selected_month: str) -> None:
    mk = compute_monthly_kpis(base_filtered, selected_month)
    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("Tin mới trong tháng", mk["new_jobs"], delta=_fmt_delta_int(mk["new_jobs_delta"]) if mk["has_prev_data"] else "N/A")
    c2.metric("Tin đang mở trong tháng", mk["active_jobs"])
    c3.metric("Doanh nghiệp tuyển", mk["companies"], delta=_fmt_delta_int(mk["companies_delta"]) if mk["has_prev_data"] else "N/A")
    med_str = f"{mk['median_salary_vnd']:,} đ" if mk["median_salary_vnd"] else "N/A"
    sal_delta = f"{mk['median_salary_delta_vnd']:+,} đ" if mk["median_salary_delta_vnd"] is not None else ("N/A" if not mk["has_prev_data"] else None)
    c4.metric("Lương trung vị", med_str, delta=sal_delta)
    pct_delta = f"{mk['disclosed_salary_delta_pp']:+.1f} pp" if mk["disclosed_salary_delta_pp"] is not None else ("N/A" if not mk["has_prev_data"] else None)
    c5.metric("Công khai lương", f"{mk['disclosed_salary_pct']}%", delta=pct_delta)
    c6.metric("Tháng so sánh", mk["prev_month"] if mk["has_prev_data"] else "Chưa có dữ liệu")


def _render_skill_momentum_section(base_filtered: pd.DataFrame, selected_month: str) -> None:
    st.subheader(f"Kỹ năng tăng mạnh (Skill Momentum — {selected_month})")
    ctrl1, ctrl2 = st.columns([1, 2])
    min_jobs = int(
        ctrl1.number_input(
            "Ngưỡng tin tối thiểu (min_jobs)",
            min_value=1,
            max_value=50,
            value=3,
            step=1,
            key="skill_momentum_min_jobs",
        )
    )
    group_choices = list(SKILL_GROUP_ORDER)
    sel_groups = ctrl2.multiselect("Nhóm kỹ năng", group_choices, default=group_choices)

    mom_df = compute_skill_momentum(
        base_filtered,
        selected_month,
        min_jobs=min_jobs,
        group_filter=sel_groups if sel_groups else None,
    )
    if mom_df.empty:
        st.info("Không có kỹ năng nào đạt ngưỡng lọc trong tháng này.")
        return

    col_chart, col_tbl = st.columns([1, 1])
    with col_chart:
        top_mom = mom_df.head(15).copy()
        if top_mom["delta_pp"].notna().any():
            fig_mom = px.bar(
                top_mom,
                x="delta_pp",
                y="skill",
                color="status",
                orientation="h",
                title="Biến động tỷ trọng kỹ năng (Δpp so với tháng trước)",
                labels={"delta_pp": "Δ Tỷ trọng (pp)", "skill": "Kỹ năng", "status": "Trạng thái"},
            )
        else:
            fig_mom = px.bar(
                top_mom,
                x="current_count",
                y="skill",
                orientation="h",
                title="Số tin theo kỹ năng (chưa có tháng trước để so sánh)",
                labels={"current_count": "Số tin", "skill": "Kỹ năng"},
            )
        fig_mom.update_layout(yaxis={"categoryorder": "total ascending"})
        st.plotly_chart(fig_mom, use_container_width=True)

    with col_tbl:
        display_mom = mom_df.rename(
            columns={
                "skill": "Kỹ năng",
                "group": "Nhóm",
                "current_count": "Tháng này",
                "prev_count": "Tháng trước",
                "delta_n": "ΔN",
                "share_pct": "Tỷ trọng (%)",
                "delta_pp": "Δpp",
                "status": "Trạng thái",
            }
        )
        st.dataframe(
            display_mom[["Kỹ năng", "Nhóm", "Tháng này", "Tháng trước", "ΔN", "Tỷ trọng (%)", "Δpp", "Trạng thái"]],
            use_container_width=True,
        )


def _render_salary_and_district(view_df: pd.DataFrame) -> None:
    st.subheader("Mặt bằng lương theo Vị trí × Cấp bậc & Phân bố Quận/Huyện")
    col_sal, col_dist = st.columns(2)

    with col_sal:
        sal_tbl = compute_salary_by_role_level(view_df)
        if sal_tbl.empty:
            st.info("Chưa có dữ liệu lương theo vị trí × cấp bậc.")
        else:
            st.dataframe(
                sal_tbl.rename(
                    columns={
                        "role_category": "Nhóm vị trí",
                        "level": "Cấp bậc",
                        "job_count": "Số tin",
                        "disclosed_count": "Có lương",
                        "p25_vnd": "P25 (VND)",
                        "median_vnd": "Trung vị (VND)",
                        "p75_vnd": "P75 (VND)",
                    }
                ),
                use_container_width=True,
            )

    with col_dist:
        dist_tbl = compute_district_distribution(view_df)
        if dist_tbl.empty:
            st.info("Chưa có dữ liệu phân bố quận/huyện.")
        else:
            fig_dist = px.bar(
                dist_tbl,
                x="job_count",
                y="district",
                orientation="h",
                title="Phân bố tin tuyển dụng theo Quận/Huyện Cần Thơ",
                labels={"job_count": "Số tin", "district": "Quận/Huyện"},
            )
            fig_dist.update_layout(yaxis={"categoryorder": "total ascending"})
            st.plotly_chart(fig_dist, use_container_width=True)


def _render_source_health(runs_df: pd.DataFrame, selected_month: str) -> None:
    month_arg = None if selected_month == "Tất cả" else selected_month
    st.subheader(f"Độ phủ 5 nguồn dữ liệu ({selected_month})")
    health_df = summarize_source_health(runs_df, month=month_arg)
    issues = health_df[health_df["warning"] != ""]
    if not issues.empty:
        issue_text = ", ".join(f"{r['source']} ({r['warning']})" for _, r in issues.iterrows())
        st.warning(f"Cảnh báo độ phủ nguồn: {issue_text}")
    st.dataframe(
        health_df.rename(
            columns={
                "source": "Nguồn",
                "runs_total": "Số lượt chạy",
                "runs_success": "Thành công",
                "runs_failed": "Thất bại",
                "jobs_fetched": "Tin thu thập",
                "jobs_new": "Tin mới",
                "jobs_updated": "Tin cập nhật",
                "success_rate_pct": "Tỷ lệ thành công (%)",
                "warning": "Cảnh báo",
            }
        ),
        use_container_width=True,
    )


def render_dashboard(df: pd.DataFrame, runs_df: pd.DataFrame | None = None) -> None:
    st.set_page_config(page_title="Việc làm IT Cần Thơ", page_icon="💻", layout="wide")
    st.title("Thị trường Việc làm IT tại Cần Thơ")
    st.caption("Dữ liệu thu thập tự động hằng ngày qua GitHub Actions và lưu trữ trên Supabase.")

    filtered, base_filtered, filter_summary, selected_month = _apply_filters(df)

    # 1. KPI cards
    if selected_month != "Tất cả":
        _render_monthly_kpis(base_filtered, selected_month)
    else:
        kpis = compute_kpis(filtered)
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Tin đang mở", kpis["total_active"])
        c2.metric("Tin mới (7 ngày)", kpis["new_7d"])
        c3.metric("Doanh nghiệp tuyển", kpis["active_companies"])
        med_str = f"{kpis['median_salary_vnd']:,} đ" if kpis["median_salary_vnd"] else "N/A"
        c4.metric("Lương trung vị", med_str)
        c5.metric("Công khai lương", f"{kpis['disclosed_salary_pct']}%")

    # Excel export button (always available, even on 0 rows)
    month_arg = None if selected_month == "Tất cả" else selected_month
    current_min_jobs = int(st.session_state.get("skill_momentum_min_jobs", 3))
    excel_bytes = export_jobs_to_excel(
        filtered,
        filter_summary,
        month=month_arg,
        full_df=base_filtered,
        runs_df=runs_df,
        min_jobs=current_min_jobs,
    )
    export_name = f"can_tho_it_jobs_{selected_month}.xlsx" if month_arg else "can_tho_it_jobs.xlsx"
    st.download_button(
        label="Tải báo cáo Excel (.xlsx)",
        data=excel_bytes,
        file_name=export_name,
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    if filtered.empty:
        st.info("Chưa có dữ liệu việc làm phù hợp với bộ lọc hiện tại.")
        _render_source_health(runs_df if runs_df is not None else pd.DataFrame(), selected_month)
        return

    # 2. Skill Momentum (when a specific month is selected)
    if selected_month != "Tất cả":
        _render_skill_momentum_section(base_filtered, selected_month)

    # 3. Trend chart + Role breakdown
    col_left, col_right = st.columns(2)
    with col_left:
        trend_df = filtered.copy()
        trend_df["week"] = (
            pd.to_datetime(trend_df["first_seen_at"], errors="coerce", utc=True)
            .dt.tz_localize(None)
            .dt.to_period("W")
            .astype(str)
        )
        weekly = trend_df.groupby("week", as_index=False).size().rename(columns={"size": "Số tin"})
        fig_trend = px.bar(weekly, x="week", y="Số tin", title="Xu hướng tin tuyển mới theo tuần")
        st.plotly_chart(fig_trend, use_container_width=True)

    with col_right:
        role_counts = filtered["role_category"].value_counts().reset_index()
        role_counts.columns = ["Nhóm vị trí", "Số lượng"]
        fig_role = px.pie(role_counts, names="Nhóm vị trí", values="Số lượng", title="Cơ cấu nhóm vị trí IT")
        st.plotly_chart(fig_role, use_container_width=True)

    # 4. Top Skills + Salary by Role
    col_s1, col_s2 = st.columns(2)
    with col_s1:
        skills_list = [sk for row_sk in filtered["skills"].dropna() if isinstance(row_sk, list) for sk in row_sk]
        if skills_list:
            sk_df = pd.Series(skills_list).value_counts().head(15).reset_index()
            sk_df.columns = ["Kỹ năng", "Số tin"]
            fig_sk = px.bar(sk_df, x="Số tin", y="Kỹ năng", orientation="h", title="Top 15 Kỹ năng được yêu cầu")
            fig_sk.update_layout(yaxis={"categoryorder": "total ascending"})
            st.plotly_chart(fig_sk, use_container_width=True)

    with col_s2:
        sal_df = filtered.copy()
        sal_df["salary_mid"] = _midpoint_series(sal_df)
        sal_df = sal_df.dropna(subset=["salary_mid"])
        if not sal_df.empty:
            fig_sal = px.box(sal_df, x="role_category", y="salary_mid", title="Phân bố mức lương theo nhóm vị trí (VND)")
            st.plotly_chart(fig_sal, use_container_width=True)

    # 5. Salary by Role x Level & District distribution
    _render_salary_and_district(filtered)

    # 6. Top Companies
    comp_df = (
        filtered.groupby("company_name", as_index=False)
        .size()
        .rename(columns={"company_name": "Doanh nghiệp", "size": "Số vị trí"})
        .sort_values("Số vị trí", ascending=False)
        .head(10)
    )
    fig_comp = px.bar(comp_df, x="Số vị trí", y="Doanh nghiệp", orientation="h", title="Top 10 Doanh nghiệp tuyển IT tại Cần Thơ")
    fig_comp.update_layout(yaxis={"categoryorder": "total ascending"})
    st.plotly_chart(fig_comp, use_container_width=True)

    # 7. Source health panel
    _render_source_health(runs_df if runs_df is not None else pd.DataFrame(), selected_month)

    # 8. Detail table
    st.subheader("Danh sách việc làm chi tiết")
    detail_df = filtered.copy()
    detail_df["job_url"] = detail_df.apply(_extract_job_url, axis=1)
    display_cols = [
        c
        for c in ["title", "company_name", "district", "work_mode", "role_category", "level", "salary_raw", "primary_source", "job_url"]
        if c in detail_df.columns
    ]
    st.dataframe(
        detail_df[display_cols],
        use_container_width=True,
        column_config={"job_url": st.column_config.LinkColumn("Link gốc", display_text="Mở tin gốc")},
    )


def _extract_job_url(row: pd.Series) -> str:
    urls = row.get("source_urls")
    primary = row.get("primary_source")
    if isinstance(urls, dict) and urls:
        if primary and primary in urls:
            return str(urls[primary])
        return str(next(iter(urls.values())))
    return ""


def main() -> None:
    df = load_jobs_data()
    runs_df = load_crawl_runs_data()
    render_dashboard(df, runs_df=runs_df)


if __name__ == "__main__":
    main()
