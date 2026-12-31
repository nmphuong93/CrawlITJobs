from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

import pandas as pd

from crawlit.processing.enricher import get_skill_group

CORE_SOURCES: tuple[str, ...] = (
    "vieclamcantho",
    "topcv",
    "careerviet",
    "vietnamworks",
    "topdev",
)

_MONTH_RE = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")


def month_bounds_utc(month: str) -> tuple[datetime, datetime]:
    """Return [start, next_month_start) UTC bounds for a YYYY-MM string."""
    match = _MONTH_RE.match(month.strip())
    if not match:
        raise ValueError(f"Invalid month format '{month}'; expected YYYY-MM")
    year = int(match.group(1))
    mon = int(match.group(2))
    start = datetime(year, mon, 1, tzinfo=timezone.utc)
    if mon == 12:
        end = datetime(year + 1, 1, 1, tzinfo=timezone.utc)
    else:
        end = datetime(year, mon + 1, 1, tzinfo=timezone.utc)
    return start, end


def previous_month(month: str) -> str:
    """Return the preceding YYYY-MM string."""
    start, _ = month_bounds_utc(month)
    if start.month == 1:
        return f"{start.year - 1:04d}-12"
    return f"{start.year:04d}-{start.month - 1:02d}"


def available_months(df: pd.DataFrame) -> list[str]:
    """Return sorted descending YYYY-MM strings present in first_seen_at."""
    if df.empty or "first_seen_at" not in df:
        return []
    ts = pd.to_datetime(df["first_seen_at"], errors="coerce", utc=True).dropna()
    if ts.empty:
        return []
    months = ts.dt.strftime("%Y-%m").unique().tolist()
    return sorted(months, reverse=True)


def midpoint_salary_series(df: pd.DataFrame) -> pd.Series:
    """Compute monthly VND midpoint salary per row safely."""
    if df.empty:
        return pd.Series(dtype="float64")
    raw_min = df["salary_min_vnd"] if "salary_min_vnd" in df else pd.Series(index=df.index, dtype="float64")
    raw_max = df["salary_max_vnd"] if "salary_max_vnd" in df else pd.Series(index=df.index, dtype="float64")
    s_min = pd.to_numeric(raw_min, errors="coerce")
    s_max = pd.to_numeric(raw_max, errors="coerce")
    return s_min.combine(s_max, lambda a, b: (a + b) / 2.0 if pd.notna(a) and pd.notna(b) else (a if pd.notna(a) else b))


def filter_jobs_by_month(df: pd.DataFrame, month: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (new_in_month_df, active_in_month_df) for a YYYY-MM period."""
    start, end = month_bounds_utc(month)
    if df.empty or "first_seen_at" not in df:
        empty = df.iloc[0:0].copy()
        return empty, empty.copy()

    first_seen = pd.to_datetime(df["first_seen_at"], errors="coerce", utc=True)
    new_mask = (first_seen >= start) & (first_seen < end)
    new_df = df.loc[new_mask].copy()

    last_seen = (
        pd.to_datetime(df["last_seen_at"], errors="coerce", utc=True)
        if "last_seen_at" in df
        else pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns, UTC]")
    )
    is_active = (
        df["is_active"].fillna(False).astype(bool)
        if "is_active" in df
        else pd.Series(False, index=df.index)
    )
    active_mask = (first_seen < end) & ((last_seen >= start) | is_active)
    active_df = df.loc[active_mask].copy()
    return new_df, active_df


def _snapshot_metrics(df: pd.DataFrame) -> dict[str, Any]:
    if df.empty:
        return {
            "new_jobs": 0,
            "companies": 0,
            "median_salary_vnd": None,
            "disclosed_salary_pct": 0.0,
        }
    mids = midpoint_salary_series(df)
    valid_mids = mids.dropna()
    median_sal = int(valid_mids.median()) if not valid_mids.empty else None
    is_neg = df["is_negotiable"].fillna(True).astype(bool) if "is_negotiable" in df else pd.Series(True, index=df.index)
    disclosed = int((~is_neg & mids.notna()).sum())
    companies = int(df["company_norm"].nunique()) if "company_norm" in df else int(df["company_name"].nunique()) if "company_name" in df else 0
    return {
        "new_jobs": int(len(df)),
        "companies": companies,
        "median_salary_vnd": median_sal,
        "disclosed_salary_pct": round(100.0 * disclosed / len(df), 1),
    }


def compute_monthly_kpis(df: pd.DataFrame, month: str) -> dict[str, Any]:
    """Compute monthly KPIs (on new first_seen_at jobs) with MoM deltas and active context."""
    prev = previous_month(month)
    cur_new, cur_active = filter_jobs_by_month(df, month)
    prev_new, _ = filter_jobs_by_month(df, prev)

    cur_m = _snapshot_metrics(cur_new)
    has_prev = not prev_new.empty
    prev_m = _snapshot_metrics(prev_new) if has_prev else None

    def _delta_int(key: str) -> int | None:
        if not prev_m or cur_m[key] is None or prev_m[key] is None:
            return None
        return int(cur_m[key] - prev_m[key])

    def _delta_float(key: str) -> float | None:
        if not prev_m or cur_m[key] is None or prev_m[key] is None:
            return None
        return round(float(cur_m[key] - prev_m[key]), 1)

    return {
        "month": month,
        "prev_month": prev,
        "has_prev_data": has_prev,
        "new_jobs": cur_m["new_jobs"],
        "new_jobs_delta": _delta_int("new_jobs"),
        "active_jobs": int(len(cur_active)),
        "companies": cur_m["companies"],
        "companies_delta": _delta_int("companies"),
        "median_salary_vnd": cur_m["median_salary_vnd"],
        "median_salary_delta_vnd": _delta_int("median_salary_vnd"),
        "disclosed_salary_pct": cur_m["disclosed_salary_pct"],
        "disclosed_salary_delta_pp": _delta_float("disclosed_salary_pct"),
    }


def _count_skills(df: pd.DataFrame) -> dict[str, int]:
    counts: dict[str, int] = {}
    if df.empty or "skills" not in df:
        return counts
    for skills in df["skills"].dropna():
        if not isinstance(skills, (list, tuple, set)):
            continue
        for sk in set(skills):
            if sk:
                counts[str(sk)] = counts.get(str(sk), 0) + 1
    return counts


def compute_skill_momentum(
    df: pd.DataFrame,
    month: str,
    *,
    min_jobs: int = 3,
    group_filter: list[str] | None = None,
) -> pd.DataFrame:
    """Rank monthly skill momentum on new jobs by share delta (pp) and count delta."""
    cols = [
        "skill",
        "group",
        "current_count",
        "prev_count",
        "delta_n",
        "share_pct",
        "prev_share_pct",
        "delta_pp",
        "status",
    ]
    cur_new, _ = filter_jobs_by_month(df, month)
    prev_new, _ = filter_jobs_by_month(df, previous_month(month))

    total_cur = len(cur_new)
    if total_cur == 0:
        return pd.DataFrame(columns=cols)

    total_prev = len(prev_new)
    cur_counts = _count_skills(cur_new)
    prev_counts = _count_skills(prev_new) if total_prev > 0 else {}
    allowed_groups = set(group_filter) if group_filter else None

    rows: list[dict[str, Any]] = []
    for skill, cur_n in cur_counts.items():
        if cur_n < min_jobs:
            continue
        group = get_skill_group(skill)
        if allowed_groups is not None and group not in allowed_groups:
            continue
        share_pct = round(100.0 * cur_n / total_cur, 1)
        if total_prev == 0:
            rows.append(
                {
                    "skill": skill,
                    "group": group,
                    "current_count": cur_n,
                    "prev_count": None,
                    "delta_n": None,
                    "share_pct": share_pct,
                    "prev_share_pct": None,
                    "delta_pp": None,
                    "status": "Chưa có tháng trước",
                }
            )
            continue

        prev_n = prev_counts.get(skill, 0)
        prev_share_pct = round(100.0 * prev_n / total_prev, 1)
        delta_n = cur_n - prev_n
        delta_pp = round((cur_n / total_cur - prev_n / total_prev) * 100.0, 1)
        if prev_n == 0:
            status = "Mới nổi"
        elif delta_pp > 0 or (delta_pp == 0 and delta_n > 0):
            status = "Tăng"
        elif delta_pp < 0 or (delta_pp == 0 and delta_n < 0):
            status = "Giảm"
        else:
            status = "Ổn định"

        rows.append(
            {
                "skill": skill,
                "group": group,
                "current_count": cur_n,
                "prev_count": prev_n,
                "delta_n": delta_n,
                "share_pct": share_pct,
                "prev_share_pct": prev_share_pct,
                "delta_pp": delta_pp,
                "status": status,
            }
        )

    if not rows:
        return pd.DataFrame(columns=cols)

    out = pd.DataFrame(rows, columns=cols)
    if total_prev == 0:
        return out.sort_values(by=["current_count", "skill"], ascending=[False, True]).reset_index(drop=True)
    return out.sort_values(
        by=["delta_pp", "delta_n", "current_count", "skill"],
        ascending=[False, False, False, True],
    ).reset_index(drop=True)


def compute_salary_by_role_level(df: pd.DataFrame) -> pd.DataFrame:
    """Compute P25, median, and P75 monthly VND salary grouped by role_category x level."""
    cols = ["role_category", "level", "job_count", "disclosed_count", "p25_vnd", "median_vnd", "p75_vnd"]
    if df.empty or "role_category" not in df or "level" not in df:
        return pd.DataFrame(columns=cols)

    work = df.copy()
    work["_role"] = (
        work["role_category"].where(work["role_category"].notna(), "").astype(str).str.strip().replace("", "other_it")
    )
    work["_level"] = work["level"].where(work["level"].notna(), "").astype(str).str.strip().replace("", "unknown")
    work["_mid"] = midpoint_salary_series(work)
    rows: list[dict[str, Any]] = []
    for (role, level), grp in work.groupby(["_role", "_level"], dropna=False):
        mids = grp["_mid"].dropna()
        rows.append(
            {
                "role_category": str(role),
                "level": str(level),
                "job_count": int(len(grp)),
                "disclosed_count": int(len(mids)),
                "p25_vnd": int(mids.quantile(0.25)) if not mids.empty else None,
                "median_vnd": int(mids.median()) if not mids.empty else None,
                "p75_vnd": int(mids.quantile(0.75)) if not mids.empty else None,
            }
        )
    if not rows:
        return pd.DataFrame(columns=cols)
    return pd.DataFrame(rows, columns=cols).sort_values(
        by=["job_count", "role_category", "level"],
        ascending=[False, True, True],
    ).reset_index(drop=True)


def compute_district_distribution(df: pd.DataFrame) -> pd.DataFrame:
    """Compute job counts, share %, and median salary by Can Tho district."""
    cols = ["district", "job_count", "share_pct", "median_salary_vnd"]
    if df.empty:
        return pd.DataFrame(columns=cols)

    work = df.copy()
    district_col = work["district"] if "district" in work else pd.Series("", index=work.index)
    work["_district"] = district_col.fillna("").astype(str).str.strip().replace("", "Chưa rõ quận/huyện")
    work["_mid"] = midpoint_salary_series(work)
    total = len(work)

    rows: list[dict[str, Any]] = []
    for district, grp in work.groupby("_district"):
        mids = grp["_mid"].dropna()
        rows.append(
            {
                "district": str(district),
                "job_count": int(len(grp)),
                "share_pct": round(100.0 * len(grp) / total, 1),
                "median_salary_vnd": int(mids.median()) if not mids.empty else None,
            }
        )
    return pd.DataFrame(rows, columns=cols).sort_values(
        by=["job_count", "district"],
        ascending=[False, True],
    ).reset_index(drop=True)


def summarize_source_health(
    runs_df: pd.DataFrame,
    month: str | None = None,
    sources: tuple[str, ...] = CORE_SOURCES,
) -> pd.DataFrame:
    """Summarize crawl_runs reliability across the 5 core sources for a given month."""
    cols = [
        "source",
        "runs_total",
        "runs_success",
        "runs_failed",
        "jobs_fetched",
        "jobs_new",
        "jobs_updated",
        "success_rate_pct",
        "warning",
    ]
    scoped = runs_df.copy()
    if month and not scoped.empty and "started_at" in scoped:
        start, end = month_bounds_utc(month)
        ts = pd.to_datetime(scoped["started_at"], errors="coerce", utc=True)
        scoped = scoped.loc[(ts >= start) & (ts < end)]

    rows: list[dict[str, Any]] = []
    for src in sources:
        if scoped.empty or "source" not in scoped:
            src_df = pd.DataFrame()
        else:
            src_df = scoped.loc[scoped["source"] == src]

        total = int(len(src_df))
        if total == 0:
            rows.append(
                {
                    "source": src,
                    "runs_total": 0,
                    "runs_success": 0,
                    "runs_failed": 0,
                    "jobs_fetched": 0,
                    "jobs_new": 0,
                    "jobs_updated": 0,
                    "success_rate_pct": 0.0,
                    "warning": "Không có lượt chạy",
                }
            )
            continue

        statuses = src_df["status"].astype(str) if "status" in src_df else pd.Series("", index=src_df.index)
        success = int((statuses == "success").sum())
        failed = int((statuses == "failed").sum())
        fetched_col = src_df["jobs_fetched"] if "jobs_fetched" in src_df else pd.Series(0, index=src_df.index)
        new_col = src_df["jobs_new"] if "jobs_new" in src_df else pd.Series(0, index=src_df.index)
        upd_col = src_df["jobs_updated"] if "jobs_updated" in src_df else pd.Series(0, index=src_df.index)
        fetched = int(pd.to_numeric(fetched_col, errors="coerce").fillna(0).sum())
        new_cnt = int(pd.to_numeric(new_col, errors="coerce").fillna(0).sum())
        upd_cnt = int(pd.to_numeric(upd_col, errors="coerce").fillna(0).sum())
        rate = round(100.0 * success / total, 1)

        if success == 0 and failed > 0:
            warning = "Lỗi toàn bộ"
        elif failed > 0 and rate < 50.0:
            warning = "Bị chặn / lỗi nặng"
        elif fetched == 0:
            warning = "0 tin thu thập"
        elif (new_cnt + upd_cnt) == 0:
            warning = "0 tin IT hợp lệ"
        elif failed > 0 and rate < 95.0:
            warning = "Có lỗi crawl"
        elif failed > 0:
            warning = "Lỗi nhẹ"
        else:
            warning = ""

        rows.append(
            {
                "source": src,
                "runs_total": total,
                "runs_success": success,
                "runs_failed": failed,
                "jobs_fetched": fetched,
                "jobs_new": new_cnt,
                "jobs_updated": upd_cnt,
                "success_rate_pct": rate,
                "warning": warning,
            }
        )

    return pd.DataFrame(rows, columns=cols)
