from __future__ import annotations

import re


def parse_money(value) -> float | None:
    if value is None:
        return None
    text = str(value)
    match = re.search(r"(\d+(?:,\d{3})*(?:\.\d+)?)", text)
    if not match:
        return None
    try:
        return float(match.group(1).replace(",", ""))
    except ValueError:
        return None


def parse_count(value) -> int | None:
    if value is None:
        return None
    text = str(value)
    match = re.search(r"(\d+(?:,\d{3})*(?:\.\d+)?)([KkMm]?)", text)
    if not match:
        return None
    try:
        number = float(match.group(1).replace(",", ""))
    except ValueError:
        return None
    suffix = match.group(2).lower()
    if suffix == "k":
        number *= 1_000
    elif suffix == "m":
        number *= 1_000_000
    return int(number)


def parse_bought_past_month(value) -> int | None:
    if value is None:
        return None
    text = str(value).lower()
    if "bought" not in text:
        return None
    return parse_count(text)


def parse_bsr(value) -> int | None:
    if value is None:
        return None
    text = str(value)
    match = re.search(r"#\s?([\d,]+)", text)
    if not match:
        match = re.search(r"\b([\d,]+)\b", text)
    if not match:
        return None
    try:
        return int(match.group(1).replace(",", ""))
    except ValueError:
        return None


def estimate_monthly_units(price: float | None, bought_past_month: int | None = None, bsr: int | None = None, review_count: int | None = None) -> tuple[int | None, str]:
    if bought_past_month:
        return bought_past_month, f"Amazon 'bought in past month' signal shows at least {bought_past_month:,} units/month."
    if bsr:
        units = estimate_units_from_bsr(bsr)
        return units, f"Estimated from BSR #{bsr:,} using a conservative category-agnostic BSR band."
    if review_count:
        units = max(5, min(500, int(review_count / 18)))
        return units, "Estimated from review count as a weak demand proxy; confidence is low without BSR or buy-box sales signal."
    return None, "No sales indicator found."


def estimate_units_from_bsr(bsr: int) -> int:
    if bsr <= 100:
        return 6000
    if bsr <= 500:
        return 3000
    if bsr <= 1000:
        return 1600
    if bsr <= 5000:
        return 550
    if bsr <= 10000:
        return 275
    if bsr <= 25000:
        return 110
    if bsr <= 50000:
        return 55
    if bsr <= 100000:
        return 25
    if bsr <= 250000:
        return 10
    return 4


def estimate_revenue(price: float | None, units: int | None) -> float | None:
    if price is None or units is None:
        return None
    return round(price * units, 2)
