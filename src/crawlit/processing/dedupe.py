from __future__ import annotations

import hashlib
import re
import unicodedata

_COMPANY_PREFIX_PATTERNS: tuple[str, ...] = (
    r"\bcong ty co phan\b",
    r"\bcong ty tnhh mtv\b",
    r"\bcong ty tnhh\b",
    r"\bcong ty cp\b",
    r"\bcong ty\b",
    r"\bcty tnhh\b",
    r"\bcty cp\b",
    r"\bchi nhanh\b",
)


def normalize_text(text: str) -> str:
    """Lowercase, strip Vietnamese accents, collapse punctuation and whitespace."""
    lowered = text.lower().replace("đ", "d")
    nfkd = unicodedata.normalize("NFKD", lowered)
    ascii_only = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    cleaned = re.sub(r"[^a-z0-9\s]+", " ", ascii_only)
    return re.sub(r"\s+", " ", cleaned).strip()


def normalize_company(name: str) -> str:
    """Normalize company name by stripping legal entity prefixes."""
    norm = normalize_text(name)
    for pattern in _COMPANY_PREFIX_PATTERNS:
        norm = re.sub(pattern, " ", norm)
    return re.sub(r"\s+", " ", norm).strip()


def compute_dedupe_hash(company_name: str, title: str, work_mode: str) -> str:
    """Compute stable SHA-256 hash for cross-board deduplication."""
    key = f"{normalize_company(company_name)}|{normalize_text(title)}|{work_mode.strip().lower()}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()
