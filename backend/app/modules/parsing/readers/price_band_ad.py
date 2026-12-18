"""Price band advertisement reader (Unit 7.10)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.exceptions import Conflict, ExtractionError
from app.modules.parsing.readers._pages import load_document, load_page_texts
from app.modules.parsing.readers._text_utils import (
    parse_decimal_token,
    parse_indian_date,
    parse_inr_amount,
    parse_price_band_values,
    snapshot_staleness,
    split_key_value,
)


@dataclass(frozen=True)
class PriceBandAd:
    document_id: str
    issuer_name: str | None
    price_band_lower: Decimal | None
    price_band_upper: Decimal | None
    face_value: Decimal | None
    lot_size: Decimal | None
    fresh_issue_amount: Decimal | None
    fresh_issue_unit: str | None
    ofs_amount: Decimal | None
    ofs_unit: str | None
    total_issue_size: Decimal | None
    total_issue_unit: str | None
    anchor_bidding_date: date | None
    issue_open_date: date | None
    issue_close_date: date | None
    price_band_status: str
    retrieved_at: datetime | None
    is_stale: bool


def parse_price_band_ad(
    session: Session,
    document_id: str,
    *,
    as_of: datetime | None = None,
) -> PriceBandAd:
    """Parse a Price Band Advertisement into verified or not_yet_determined pricing metadata."""
    document = load_document(session, document_id)
    pages = load_page_texts(session, document_id)
    text = "\n".join(page_text for _, page_text in pages)
    if not text.strip():
        raise ExtractionError(
            message="Price band advertisement has no readable text",
            details={"document_id": document_id},
        )

    issuer_name: str | None = None
    price_band_lower: Decimal | None = None
    price_band_upper: Decimal | None = None
    price_band_status = "not_yet_determined"
    seen_price_field = False
    face_value: Decimal | None = None
    lot_size: Decimal | None = None
    fresh_issue_amount: Decimal | None = None
    fresh_issue_unit: str | None = None
    ofs_amount: Decimal | None = None
    ofs_unit: str | None = None
    total_issue_size: Decimal | None = None
    total_issue_unit: str | None = None
    anchor_bidding_date: date | None = None
    issue_open_date: date | None = None
    issue_close_date: date | None = None

    for line in text.splitlines():
        kv = split_key_value(line)
        if kv is None:
            continue
        key, val = kv

        if key in {"company name", "issuer name", "issuer"}:
            issuer_name = val
        elif "price band" in key or key in {"floor price", "cap price", "issue price"}:
            seen_price_field = True
            if key == "floor price":
                parsed = parse_decimal_token(val)
                if parsed is not None:
                    price_band_lower = parsed
            elif key == "cap price":
                parsed = parse_decimal_token(val)
                if parsed is not None:
                    price_band_upper = parsed
            else:
                low, high, status = parse_price_band_values(val)
                price_band_lower = low
                price_band_upper = high
                price_band_status = status
        elif "face value" in key:
            face_value = parse_decimal_token(val)
        elif key in {"bid lot", "lot size", "minimum bid lot", "market lot"}:
            lot_size = parse_decimal_token(val)
        elif "fresh issue" in key:
            amt = parse_inr_amount(val)
            if amt is not None:
                fresh_issue_amount, fresh_issue_unit = amt
        elif "offer for sale" in key or key in {"ofs", "ofs size", "ofs amount"}:
            amt = parse_inr_amount(val)
            if amt is not None:
                ofs_amount, ofs_unit = amt
        elif "total issue" in key or key == "issue size":
            amt = parse_inr_amount(val)
            if amt is not None:
                total_issue_size, total_issue_unit = amt
        elif "anchor" in key and "date" in key:
            anchor_bidding_date = parse_indian_date(val)
        elif "open" in key and "date" in key:
            issue_open_date = parse_indian_date(val)
        elif "close" in key and "date" in key:
            issue_close_date = parse_indian_date(val)

    if price_band_lower is not None and price_band_upper is not None:
        if price_band_lower > price_band_upper:
            raise Conflict(
                message="Price band lower exceeds price band upper",
                details={
                    "lower": str(price_band_lower),
                    "upper": str(price_band_upper),
                },
            )
        price_band_status = "verified"

    if (
        issue_open_date is not None
        and issue_close_date is not None
        and issue_close_date < issue_open_date
    ):
        raise Conflict(
            message="Issue close date is earlier than issue open date",
            details={
                "issue_open_date": issue_open_date.isoformat(),
                "issue_close_date": issue_close_date.isoformat(),
            },
        )

    has_any_signal = seen_price_field or any(
        item is not None
        for item in (
            price_band_lower,
            price_band_upper,
            lot_size,
            fresh_issue_amount,
            ofs_amount,
            total_issue_size,
            issue_open_date,
            issue_close_date,
        )
    )
    if not has_any_signal:
        raise ExtractionError(
            message="Price band advertisement fields were not found",
            details={"document_id": document_id},
        )

    retrieved_at, stale = snapshot_staleness(document, as_of=as_of)
    return PriceBandAd(
        document_id=document.id,
        issuer_name=issuer_name,
        price_band_lower=price_band_lower,
        price_band_upper=price_band_upper,
        face_value=face_value,
        lot_size=lot_size,
        fresh_issue_amount=fresh_issue_amount,
        fresh_issue_unit=fresh_issue_unit,
        ofs_amount=ofs_amount,
        ofs_unit=ofs_unit,
        total_issue_size=total_issue_size,
        total_issue_unit=total_issue_unit,
        anchor_bidding_date=anchor_bidding_date,
        issue_open_date=issue_open_date,
        issue_close_date=issue_close_date,
        price_band_status=price_band_status,
        retrieved_at=retrieved_at,
        is_stale=stale,
    )
