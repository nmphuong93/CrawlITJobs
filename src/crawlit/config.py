from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    """Application settings loaded from environment variables."""

    supabase_url: str
    supabase_anon_key: str
    supabase_service_role_key: str
    request_delay_min: float = 1.0
    request_delay_max: float = 3.0
    stale_days: int = 7
    usd_to_vnd: int = 25_000
    topcv_proxy: str = ""
    topcv_stealthy: bool = False
    topdev_proxy: str = ""
    topdev_stealthy: bool = False

    @classmethod
    def from_env(cls) -> Settings:
        load_dotenv()
        return cls(
            supabase_url=os.getenv("SUPABASE_URL", "").strip(),
            supabase_anon_key=os.getenv("SUPABASE_ANON_KEY", "").strip(),
            supabase_service_role_key=os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip(),
            request_delay_min=float(os.getenv("REQUEST_DELAY_MIN", "1.0")),
            request_delay_max=float(os.getenv("REQUEST_DELAY_MAX", "3.0")),
            stale_days=int(os.getenv("STALE_DAYS", "7")),
            usd_to_vnd=int(os.getenv("USD_TO_VND", "25000")),
            topcv_proxy=os.getenv("TOPCV_PROXY", "").strip(),
            topcv_stealthy=os.getenv("TOPCV_STEALTHY", "0").strip().lower()
            in {"1", "true", "yes", "on"},
            topdev_proxy=os.getenv("TOPDEV_PROXY", "").strip(),
            topdev_stealthy=os.getenv("TOPDEV_STEALTHY", "0").strip().lower()
            in {"1", "true", "yes", "on"},
        )
