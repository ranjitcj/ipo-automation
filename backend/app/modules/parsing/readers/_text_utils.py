"""Shared text, date, price-band, and staleness helpers for Unit 7 readers."""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from app.core.clock import utc_now
from app.core.exceptions import Conflict, InvalidNumber, PlaceholderValue
from app.core.numeric import is_placeholder, parse_indian_number
from app.modules.ingestion.snapshots import MARKET_DATA_DOC_TYPES, is_stale


_DATE_PATTERNS: tuple[tuple[re.Pattern[str], tuple[str, ...]], ...] = (
    (re.compile(r"\b(\d{4}-\d{2}-\d{2})\b"), ("%Y-%m-%d",)),
    (re.compile(r"\b(\d{1,2}-[A-Za-z]{3,9}-\d{4})\b"), ("%d-%b-%Y", "%d-%B-%Y")),
    (re.compile(r"\b(\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})\b"), ("%d %b %Y", "%d %B %Y")),
    (
        re.compile(r"\b([A-Za-z]{3,9}\s+\d{1,2},\s*\d{4})\b"),
        ("%b %d, %Y", "%B %d, %Y"),
    ),
    (re.compile(r"\b(\d{1,2}/\d{2}/\d{4})\b"), ("%d/%m/%Y",)),
    (re.compile(r"\b(\d{1,2}-\d{2}-\d{4})\b"), ("%d-%m-%Y",)),
    (re.compile(r"\b(\d{1,2}\.\d{2}\.\d{4})\b"), ("%d.%m.%Y",)),
)

_AMOUNT_RE = re.compile(
    r"(?:INR|Rs\.?|₹)?\s*([0-9][0-9,]*(?:\.\d+)?)\s*(crore|crores|cr\.?|lakh|lakhs|million|mn|thousand)?",
    re.IGNORECASE,
)

_PRICE_RANGE_RE = re.compile(
    r"(?:INR|Rs\.?|₹)?\s*([0-9][0-9,]*(?:\.\d+)?)\s*(?:to|-|–|—)\s*(?:INR|Rs\.?|₹)?\s*([0-9][0-9,]*(?:\.\d+)?)",
    re.IGNORECASE,
)

_SINGLE_PRICE_RE = re.compile(
    r"(?:INR|Rs\.?|₹)?\s*([0-9][0-9,]*(?:\.\d+)?)",
    re.IGNORECASE,
)

_UNIT_MAP = {
    "crore": "INR crore",
    "crores": "INR crore",
    "cr": "INR crore",
    "cr.": "INR crore",
    "lakh": "INR lakh",
    "lakhs": "INR lakh",
    "million": "INR million",
    "mn": "INR million",
    "thousand": "INR thousand",
}

_PENDING_PHRASES = (
    "to be decided",
    "not yet determined",
    "to be announced",
    "tbd",
    "tba",
)


def parse_indian_date(raw: str) -> date | None:
    """Parse a date string using common Indian filing and NSE formats."""
    if not isinstance(raw, str) or not raw.strip():
        return None
    text = re.sub(r"\s+", " ", raw.strip())
    for pattern, formats in _DATE_PATTERNS:
        match = pattern.search(text)
        if not match:
            continue
        candidate = re.sub(r",\s+", ", ", match.group(1))
        for fmt in formats:
            try:
                return datetime.strptime(candidate, fmt).date()
            except ValueError:
                continue
    return None


def parse_decimal_token(raw: str) -> Decimal | None:
    """Extract a Decimal from a numeric token using Indian number rules."""
    if not isinstance(raw, str):
        return None
    cleaned = raw.strip()
    if not cleaned or is_placeholder(cleaned):
        return None
    cleaned = re.sub(r"^(?:INR|Rs\.?|₹)\s*", "", cleaned, flags=re.IGNORECASE).strip()
    cleaned = re.sub(r"\s*(?:equity\s+)?shares$", "", cleaned, flags=re.IGNORECASE).strip()
    cleaned = re.sub(r"x$", "", cleaned, flags=re.IGNORECASE).strip()
    try:
        parsed = parse_indian_number(cleaned)
    except (InvalidNumber, PlaceholderValue):
        return None
    return parsed if isinstance(parsed, Decimal) else None


def parse_inr_amount(raw: str) -> tuple[Decimal, str] | None:
    """Parse a monetary amount and return (Decimal, canonical_unit)."""
    if not isinstance(raw, str) or not raw.strip():
        return None
    if is_placeholder(raw.strip()):
        return None
    match = _AMOUNT_RE.search(raw.strip())
    if not match:
        return None
    try:
        parsed = parse_indian_number(match.group(1))
    except (InvalidNumber, PlaceholderValue):
        return None
    if not isinstance(parsed, Decimal):
        return None
    unit_token = (match.group(2) or "").strip().casefold()
    unit = _UNIT_MAP.get(unit_token, "INR")
    return parsed, unit


def parse_price_band_values(raw: str) -> tuple[Decimal | None, Decimal | None, str]:
    """Parse a price band range, fixed price, or placeholder into (lower, upper, status)."""
    cleaned = raw.strip()
    if not cleaned or is_placeholder(cleaned) or any(
        phrase in cleaned.casefold() for phrase in _PENDING_PHRASES
    ):
        return None, None, "not_yet_determined"

    range_match = _PRICE_RANGE_RE.search(cleaned)
    if range_match:
        low_raw, high_raw = range_match.group(1), range_match.group(2)
        low = parse_decimal_token(low_raw)
        high = parse_decimal_token(high_raw)
        if low is not None and high is not None:
            if low > high:
                raise Conflict(
                    message="Price band lower exceeds price band upper",
                    details={"lower": str(low), "upper": str(high)},
                )
            return low, high, "verified"

    single_match = _SINGLE_PRICE_RE.search(cleaned)
    if single_match:
        price = parse_decimal_token(single_match.group(1))
        if price is not None:
            return price, price, "verified"

    return None, None, "not_yet_determined"


def split_key_value(line: str) -> tuple[str, str] | None:
    """Split a 'Key: Value' or 'Key | Value' line into (normalised_key, value)."""
    stripped = line.strip()
    if not stripped:
        return None
    for sep in (":", "|", "\t"):
        if sep in stripped:
            key, value = stripped.split(sep, 1)
            norm = re.sub(r"\s+", " ", key.strip().casefold())
            if norm and value.strip():
                return norm, value.strip()
    return None


def snapshot_staleness(
    document: Any,
    as_of: datetime | None = None,
) -> tuple[datetime | None, bool]:
    """Return (retrieved_at, is_stale_flag) without failing when retrieved_at is absent."""
    retrieved_at = getattr(document, "retrieved_at", None)
    if retrieved_at is None:
        return None, False
    doc_type = getattr(document, "doc_type", None) or "SNAPSHOT"
    if doc_type not in MARKET_DATA_DOC_TYPES:
        return retrieved_at, False
    return retrieved_at, is_stale(document, as_of or utc_now())
