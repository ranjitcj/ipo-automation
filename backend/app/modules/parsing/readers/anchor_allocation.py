"""Anchor allocation letter reader (Unit 7.8)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.exceptions import Conflict, ExtractionError
from app.modules.parsing.readers._pages import load_page_texts


DEFAULT_CATEGORY_RULES: tuple[tuple[str, str], ...] = (
    ("mutual fund", "MF"),
    ("life insurance", "LIFE_INSURER"),
    ("life insurer", "LIFE_INSURER"),
    ("foreign portfolio", "FPI"),
    ("fpi", "FPI"),
)

_STATED_TOTAL = re.compile(
    r"stated\s+anchor\s+shares\s*:\s*([0-9][0-9,]*)",
    re.IGNORECASE,
)
_ROW = re.compile(
    r"^(?P<name>.+?)\s*\|\s*(?P<schemes>\d+)\s*\|\s*(?P<shares>[0-9][0-9,]*)\s*\|\s*(?P<amount>[0-9][0-9,]*\.?[0-9]*)\s*$"
)
_QUANT = Decimal("0.01")


@dataclass(frozen=True)
class AnchorAllocationRow:
    investor_name: str
    category: str
    schemes_count: int
    shares: Decimal
    amount: Decimal
    pct_of_anchor: Decimal
    low_confidence: bool


@dataclass(frozen=True)
class AnchorAllocation:
    rows: tuple[AnchorAllocationRow, ...]
    stated_total: Decimal
    computed_total: Decimal


def parse_anchor_allocation(
    session: Session,
    document_id: str,
    *,
    category_map: tuple[tuple[str, str], ...] | None = None,
) -> AnchorAllocation:
    """Read anchor rows and recompute percentages. A total mismatch raises CONFLICT."""
    rules = category_map if category_map is not None else DEFAULT_CATEGORY_RULES
    pages = load_page_texts(session, document_id)
    text = "\n".join(page_text for _, page_text in pages)
    stated = _stated_total(text)
    parsed = [_parse_row(line, rules) for line in text.splitlines()]
    rows = tuple(row for row in parsed if row is not None)
    if not rows:
        raise ExtractionError(
            message="Anchor allocation table was not found",
            details={"document_id": document_id},
        )
    computed = sum((row.shares for row in rows), Decimal("0"))
    if computed != stated:
        raise Conflict(
            message="Anchor share total does not match the stated total",
            details={
                "code": "CONFLICT",
                "stated_total": str(stated),
                "computed_total": str(computed),
            },
        )
    recomputed = tuple(_with_percent(row, stated) for row in rows)
    return AnchorAllocation(rows=recomputed, stated_total=stated, computed_total=computed)


def _stated_total(text: str) -> Decimal:
    match = _STATED_TOTAL.search(text)
    if match is None:
        raise ExtractionError(message="Stated anchor share total is missing")
    total = _decimal(match.group(1))
    if total <= Decimal("0"):
        raise ExtractionError(message="Stated anchor share total must be positive")
    return total


def _parse_row(line: str, rules: tuple[tuple[str, str], ...]) -> AnchorAllocationRow | None:
    match = _ROW.match(line.strip())
    if match is None:
        return None
    name = match.group("name").strip()
    if name.casefold() in {"total", "grand total", "sub total", "sub-total"}:
        return None
    category, low_confidence = _category(name, rules)
    return AnchorAllocationRow(
        investor_name=name,
        category=category,
        schemes_count=int(match.group("schemes")),
        shares=_decimal(match.group("shares")),
        amount=_decimal(match.group("amount")),
        pct_of_anchor=Decimal("0"),
        low_confidence=low_confidence,
    )


def _category(name: str, rules: tuple[tuple[str, str], ...]) -> tuple[str, bool]:
    folded = name.casefold()
    for needle, category in rules:
        if needle.casefold() in folded:
            return category, False
    return "OTHER", True


def _with_percent(row: AnchorAllocationRow, total: Decimal) -> AnchorAllocationRow:
    percent = (row.shares / total * Decimal("100")).quantize(_QUANT)
    return AnchorAllocationRow(
        investor_name=row.investor_name,
        category=row.category,
        schemes_count=row.schemes_count,
        shares=row.shares,
        amount=row.amount,
        pct_of_anchor=percent,
        low_confidence=row.low_confidence,
    )


def _decimal(value: str) -> Decimal:
    return Decimal(value.replace(",", ""))
