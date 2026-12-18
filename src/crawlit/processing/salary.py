from __future__ import annotations

import re

from pydantic import BaseModel


class ParsedSalary(BaseModel):
    """Normalized monthly salary in VND."""

    salary_min_vnd: int | None = None
    salary_max_vnd: int | None = None
    is_negotiable: bool = True


def _parse_number(token: str) -> float:
    cleaned = token.strip()
    # Handle 1,000 or 1.000 vs decimal like 12.5
    if "," in cleaned and "." not in cleaned:
        parts = cleaned.split(",")
        if len(parts[-1]) == 3:
            cleaned = cleaned.replace(",", "")
        else:
            cleaned = cleaned.replace(",", ".")
    elif "." in cleaned and "," not in cleaned:
        parts = cleaned.split(".")
        if len(parts[-1]) == 3 and len(parts[0]) >= 1:
            cleaned = cleaned.replace(".", "")
    else:
        cleaned = cleaned.replace(",", "")
    return float(cleaned)


def parse_salary(salary_raw: str | None, usd_to_vnd: int = 25_000) -> ParsedSalary:
    """Parse Vietnamese/USD salary strings into monthly integer VND bounds."""
    if not salary_raw or not salary_raw.strip():
        return ParsedSalary(is_negotiable=True)

    text = salary_raw.strip().lower()
    if any(k in text for k in ("thỏa thuận", "thoa thuan", "cạnh tranh", "canh tranh", "negotiable")):
        return ParsedSalary(is_negotiable=True)

    numbers = re.findall(r"\d+(?:[.,]\d+)?", text)
    if not numbers:
        return ParsedSalary(is_negotiable=True)

    is_usd = "usd" in text or "$" in text
    is_million = "triệu" in text or "trieu" in text or re.search(r"\btr\b", text) is not None

    multiplier = 1
    if is_usd:
        multiplier = usd_to_vnd
    elif is_million:
        multiplier = 1_000_000

    values = [int(round(_parse_number(n) * multiplier)) for n in numbers]

    if len(values) >= 2:
        low, high = min(values[0], values[1]), max(values[0], values[1])
        return ParsedSalary(salary_min_vnd=low, salary_max_vnd=high, is_negotiable=False)

    val = values[0]
    if any(k in text for k in ("tới", "toi", "đến", "den", "up to", "max", "dưới", "duoi")):
        return ParsedSalary(salary_min_vnd=None, salary_max_vnd=val, is_negotiable=False)
    if any(k in text for k in ("từ", "tu", "trên", "tren", "from", "min", "+")):
        return ParsedSalary(salary_min_vnd=val, salary_max_vnd=None, is_negotiable=False)

    return ParsedSalary(salary_min_vnd=val, salary_max_vnd=val, is_negotiable=False)
