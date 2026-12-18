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


def _midpoint_series(df: pd.DataFrame) -> pd.Series:
    if df.empty:
        return pd.Series(dtype="float64")
    s_min = pd.to_numeric(df.get("salary_min_vnd"), errors="coerce")
    s_max = pd.to_numeric(df.get("salary_max_vnd"), errors="coerce")
    return s_min.combine(s_max, lambda a, b: (a + b) / 2.0 if pd.notna(a) and pd.notna(b) else (a if pd.notna(a) else b))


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
    first_seen = pd.to_datetime(df.get("first_seen_at"), errors="coerce", utc=True)
    is_active = df["is_active"].fillna(False).astype(bool) if "is_active" in df else pd.Series([True] * len(df))

    mids = _midpoint_series(df).dropna()
    median_salary = int(mids.median()) if not mids.empty else None
    is_neg = df["is_negotiable"].fillna(True).astype(bool) if "is_negotiable" in df else pd.Series([True] * len(df))
    has_sal = _midpoint_series(df).notna()
    disclosed_count = int((~is_neg & has_sal).sum())

    return {
        "total_active": int(is_active.sum()),
        "new_7d": int((first_seen >= now - timedelta(days=7)).sum()),
        "new_30d": int((first_seen >= now - timedelta(days=30)).sum()),
        "active_companies": int(df.loc[is_active, "company_norm"].nunique()) if "company_norm" in df else 0,
        "median_salary_vnd": median_salary,
        "disclosed_salary_pct": round(100.0 * disclosed_count / len(df), 1),
    }


def _apply_filters(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, str]]:
    if df.empty:
        return df, {"Trạng thái": "Chưa có dữ liệu"}

    st.sidebar.header("Bộ lọc")
    filtered = df.copy()
    summary: dict[str, str] = {}

    # Active filter
    status_opt = st.sidebar.selectbox("Trạng thái tin", ["Đang tuyển", "Tất cả", "Đã đóng"])
    if status_opt == "Đang tuyển" and "is_active" in filtered:
        filtered = filtered[filtered["is_active"] == True]  # noqa: E712
    elif status_opt == "Đã đóng" and "is_active" in filtered:
        filtered = filtered[filtered["is_active"] == False]  # noqa: E712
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
            filtered["title"].str.lower().str.contains(q, na=False)
            | filtered["company_name"].str.lower().str.contains(q, na=False)
        ]
        summary["Từ khóa"] = kw.strip()

    return filtered, summary


def render_dashboard(df: pd.DataFrame) -> None:
    st.set_page_config(page_title="Việc làm IT Cần Thơ", page_icon="💻", layout="wide")
    st.title("Thị trường Việc làm IT tại Cần Thơ")
    st.caption("Dữ liệu thu thập tự động hằng ngày qua GitHub Actions và lưu trữ trên Supabase.")

    filtered, filter_summary = _apply_filters(df)
    kpis = compute_kpis(filtered)

    # 1. KPI cards
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Tin đang mở", kpis["total_active"])
    c2.metric("Tin mới (7 ngày)", kpis["new_7d"])
    c3.metric("Doanh nghiệp tuyển", kpis["active_companies"])
    med_str = f"{kpis['median_salary_vnd']:,} đ" if kpis["median_salary_vnd"] else "N/A"
    c4.metric("Lương trung vị", med_str)
    c5.metric("Công khai lương", f"{kpis['disclosed_salary_pct']}%")

    # Excel export button (always available, even on 0 rows)
    excel_bytes = export_jobs_to_excel(filtered, filter_summary)
    st.download_button(
        label="Tải báo cáo Excel (.xlsx)",
        data=excel_bytes,
        file_name="can_tho_it_jobs.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    if filtered.empty:
        st.info("Chưa có dữ liệu việc làm phù hợp với bộ lọc hiện tại.")
        return

    # 2. Trend chart + 3. Role & Level breakdown
    col_left, col_right = st.columns(2)
    with col_left:
        trend_df = filtered.copy()
        trend_df["week"] = pd.to_datetime(trend_df["first_seen_at"], errors="coerce", utc=True).dt.to_period("W").astype(str)
        weekly = trend_df.groupby("week", as_index=False).size().rename(columns={"size": "Số tin"})
        fig_trend = px.bar(weekly, x="week", y="Số tin", title="Xu hướng tin tuyển mới theo tuần")
        st.plotly_chart(fig_trend, use_container_width=True)

    with col_right:
        role_counts = filtered["role_category"].value_counts().reset_index()
        role_counts.columns = ["Nhóm vị trí", "Số lượng"]
        fig_role = px.pie(role_counts, names="Nhóm vị trí", values="Số lượng", title="Cơ cấu nhóm vị trí IT")
        st.plotly_chart(fig_role, use_container_width=True)

    # 4. Top Skills + 5. Salary by Role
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

    # 6. Top Companies & Active duration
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

    # 7. Detail table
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
    render_dashboard(df)


if __name__ == "__main__":
    main()
