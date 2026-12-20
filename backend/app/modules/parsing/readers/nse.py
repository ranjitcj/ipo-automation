"""NSE issue information and post-anchor readers (Unit 7.9)."""

from __future__ import annotations

import re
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


_SUB_PIPE_ROW = re.compile(
    r"^(?P<cat>.+?)\s*\|\s*(?P<offered>[0-9][0-9,]*)\s*\|\s*(?P<bids>[0-9][0-9,]*)\s*\|\s*(?P<mult>[0-9][0-9,]*\.?[0-9]*)\s*x?\s*$",
    re.IGNORECASE,
)
_SUB_SHORT_PIPE_ROW = re.compile(
    r"^(?P<cat>.+?)\s*\|\s*(?P<mult>[0-9][0-9,]*\.?[0-9]*)\s*x\s*$",
    re.IGNORECASE,
)
_ANCHOR_CAT_PIPE_ROW = re.compile(
    r"^(?P<cat>.+?)\s*\|\s*(?P<shares>[0-9][0-9,]*)\s*(?:\|\s*(?P<amount>(?:INR|Rs\.?|₹)?\s*[0-9][0-9,]*\.?[0-9]*(?:\s*(?:crore|cr\.?|lakh))?)\s*)?$",
    re.IGNORECASE,
)
_QUANT = Decimal("0.01")

_SUB_CATEGORIES = (
    ("qualified institutional", "QIB"),
    ("qib", "QIB"),
    ("non-institutional", "NII"),
    ("non institutional", "NII"),
    ("nii", "NII"),
    ("retail", "RII"),
    ("rii", "RII"),
    ("employee", "EMPLOYEE"),
    ("shareholder", "SHAREHOLDER"),
    ("total", "TOTAL"),
)

_ANCHOR_CATEGORIES = (
    ("mutual fund", "MF"),
    ("mf", "MF"),
    ("life insurance", "LIFE_INSURER"),
    ("life insurer", "LIFE_INSURER"),
    ("insurance", "LIFE_INSURER"),
    ("foreign portfolio", "FPI"),
    ("fpi", "FPI"),
)


@dataclass(frozen=True)
class NseSubscriptionRow:
    category: str
    offered_shares: Decimal | None
    bid_shares: Decimal | None
    multiple: Decimal


@dataclass(frozen=True)
class NseIssueInfo:
    document_id: str
    issuer_name: str | None
    symbol: str | None
    issue_type: str | None
    price_band_lower: Decimal | None
    price_band_upper: Decimal | None
    issue_price: Decimal | None
    price_band_status: str
    face_value: Decimal | None
    lot_size: Decimal | None
    issue_size_shares: Decimal | None
    issue_size_amount: Decimal | None
    issue_size_unit: str | None
    issue_open_date: date | None
    issue_close_date: date | None
    allotment_date: date | None
    listing_date: date | None
    subscriptions: tuple[NseSubscriptionRow, ...]
    retrieved_at: datetime | None
    is_stale: bool


@dataclass(frozen=True)
class PostAnchorCategoryRow:
    category: str
    shares: Decimal
    amount: Decimal | None
    pct_of_anchor: Decimal


@dataclass(frozen=True)
class PostAnchorData:
    document_id: str
    issuer_name: str | None
    symbol: str | None
    anchor_price: Decimal | None
    anchor_allotted_shares: Decimal | None
    total_anchor_shares: Decimal | None
    anchor_allocation_value: Decimal | None
    anchor_allocation_unit: str | None
    qib_shares_ex_anchor: Decimal | None
    nii_shares: Decimal | None
    retail_shares: Decimal | None
    total_public_shares: Decimal | None
    lock_in_shares: Decimal | None
    category_rows: tuple[PostAnchorCategoryRow, ...]
    retrieved_at: datetime | None
    is_stale: bool


def parse_nse_issue_info(
    session: Session,
    document_id: str,
    *,
    as_of: datetime | None = None,
) -> NseIssueInfo:
    """Parse NSE Issue Information pages into structured issue metadata and subscription rows."""
    document = load_document(session, document_id)
    pages = load_page_texts(session, document_id)
    text = "\n".join(page_text for _, page_text in pages)
    if not text.strip():
        raise ExtractionError(
            message="NSE issue information document has no readable text",
            details={"document_id": document_id},
        )

    issuer_name: str | None = None
    symbol: str | None = None
    issue_type: str | None = None
    price_band_lower: Decimal | None = None
    price_band_upper: Decimal | None = None
    issue_price: Decimal | None = None
    price_band_status = "not_yet_determined"
    face_value: Decimal | None = None
    lot_size: Decimal | None = None
    issue_size_shares: Decimal | None = None
    issue_size_amount: Decimal | None = None
    issue_size_unit: str | None = None
    issue_open_date: date | None = None
    issue_close_date: date | None = None
    allotment_date: date | None = None
    listing_date: date | None = None
    subscriptions: list[NseSubscriptionRow] = []

    for line in text.splitlines():
        sub_row = _parse_subscription_row(line)
        if sub_row is not None:
            subscriptions.append(sub_row)
            continue

        kv = split_key_value(line)
        if kv is None:
            continue
        key, val = kv

        if key in {"company name", "issuer name", "issuer"}:
            issuer_name = val
        elif key in {"symbol", "nse symbol"}:
            symbol = val
        elif key in {"issue type", "security type", "category"}:
            issue_type = val
        elif "price band" in key:
            low, high, status = parse_price_band_values(val)
            price_band_lower = low
            price_band_upper = high
            price_band_status = status
        elif key in {"issue price", "offer price", "final issue price"}:
            parsed = parse_decimal_token(val)
            if parsed is not None:
                issue_price = parsed
                if price_band_lower is None and price_band_upper is None:
                    price_band_lower = parsed
                    price_band_upper = parsed
                    price_band_status = "verified"
        elif "face value" in key:
            face_value = parse_decimal_token(val)
        elif key in {"bid lot", "lot size", "market lot", "minimum bid lot"}:
            lot_size = parse_decimal_token(val)
        elif key in {"issue size", "total issue size", "public offer shares", "issue size (shares)"}:
            if "share" in val.casefold() or (
                not any(u in val.casefold() for u in ("crore", "cr", "lakh", "inr", "rs", "₹"))
            ):
                shares_val = parse_decimal_token(val)
                if shares_val is not None:
                    issue_size_shares = shares_val
            else:
                amt = parse_inr_amount(val)
                if amt is not None:
                    issue_size_amount, issue_size_unit = amt
        elif "open date" in key or "opens" in key:
            issue_open_date = parse_indian_date(val)
        elif "close date" in key or "closes" in key:
            issue_close_date = parse_indian_date(val)
        elif "allotment" in key:
            allotment_date = parse_indian_date(val)
        elif "listing" in key:
            listing_date = parse_indian_date(val)
        else:
            cat = _match_sub_category(key)
            if cat is not None:
                mult = parse_decimal_token(val)
                if mult is not None:
                    subscriptions.append(
                        NseSubscriptionRow(
                            category=cat,
                            offered_shares=None,
                            bid_shares=None,
                            multiple=mult,
                        )
                    )

    # Exchange printouts often place the label and value on separate lines.
    if issue_open_date is None or issue_close_date is None:
        period = re.search(r"(\d{2}-[A-Za-z]{3}-\d{4})\s+to\s+(\d{2}-[A-Za-z]{3}-\d{4})", text, re.I)
        if period:
            issue_open_date = issue_open_date or parse_indian_date(period.group(1))
            issue_close_date = issue_close_date or parse_indian_date(period.group(2))
    if lot_size is None:
        match = re.search(r"(?im)^\s*Bid Lot\s*\n\s*([0-9][0-9,]*)\s+Equity Shares", text)
        if match:
            lot_size = parse_decimal_token(match.group(1))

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

    has_any_signal = any(
        item is not None
        for item in (
            issuer_name,
            symbol,
            issue_type,
            price_band_lower,
            issue_price,
            lot_size,
            issue_size_shares,
            issue_size_amount,
            issue_open_date,
            issue_close_date,
        )
    ) or bool(subscriptions)

    if not has_any_signal:
        raise ExtractionError(
            message="NSE issue information fields were not found",
            details={"document_id": document_id},
        )

    retrieved_at, stale = snapshot_staleness(document, as_of=as_of)
    return NseIssueInfo(
        document_id=document.id,
        issuer_name=issuer_name,
        symbol=symbol,
        issue_type=issue_type,
        price_band_lower=price_band_lower,
        price_band_upper=price_band_upper,
        issue_price=issue_price,
        price_band_status=price_band_status,
        face_value=face_value,
        lot_size=lot_size,
        issue_size_shares=issue_size_shares,
        issue_size_amount=issue_size_amount,
        issue_size_unit=issue_size_unit,
        issue_open_date=issue_open_date,
        issue_close_date=issue_close_date,
        allotment_date=allotment_date,
        listing_date=listing_date,
        subscriptions=tuple(subscriptions),
        retrieved_at=retrieved_at,
        is_stale=stale,
    )


def parse_post_anchor(
    session: Session,
    document_id: str,
    *,
    as_of: datetime | None = None,
) -> PostAnchorData:
    """Parse NSE post-anchor bid/allocation details and reconcile category totals."""
    document = load_document(session, document_id)
    pages = load_page_texts(session, document_id)
    text = "\n".join(page_text for _, page_text in pages)
    if not text.strip():
        raise ExtractionError(
            message="NSE post-anchor document has no readable text",
            details={"document_id": document_id},
        )

    issuer_name: str | None = None
    symbol: str | None = None
    anchor_price: Decimal | None = None
    anchor_allotted_shares: Decimal | None = None
    total_anchor_shares: Decimal | None = None
    anchor_allocation_value: Decimal | None = None
    anchor_allocation_unit: str | None = None
    qib_shares_ex_anchor: Decimal | None = None
    nii_shares: Decimal | None = None
    retail_shares: Decimal | None = None
    total_public_shares: Decimal | None = None
    lock_in_shares: Decimal | None = None
    raw_cat_rows: list[tuple[str, Decimal, Decimal | None]] = []

    for line in text.splitlines():
        kv = split_key_value(line)
        if kv is not None:
            key, val = kv
            if key in {"company name", "issuer name", "issuer"}:
                issuer_name = val
                continue
            if key in {"symbol", "nse symbol"}:
                symbol = val
                continue
            if key in {"anchor price", "anchor issue price", "allocation price"}:
                anchor_price = parse_decimal_token(val)
                continue
            if key in {"anchor allotted shares", "allotted anchor shares"}:
                anchor_allotted_shares = parse_decimal_token(val)
                continue
            if key in {"total anchor shares", "anchor portion shares", "stated anchor shares"}:
                total_anchor_shares = parse_decimal_token(val)
                continue
            if key in {"anchor allocation value", "total anchor allocation value"}:
                amt = parse_inr_amount(val)
                if amt is not None:
                    anchor_allocation_value, anchor_allocation_unit = amt
                continue
            if "ex-anchor" in key or "qib shares" in key or "qib portion" in key:
                qib_shares_ex_anchor = parse_decimal_token(val)
                continue
            if "nii shares" in key or "nii portion" in key:
                nii_shares = parse_decimal_token(val)
                continue
            if "retail shares" in key or "rii shares" in key or "retail portion" in key:
                retail_shares = parse_decimal_token(val)
                continue
            if key in {"total public shares", "total public offer shares", "net issue shares"}:
                total_public_shares = parse_decimal_token(val)
                continue
            if "lock-in" in key or "lock in" in key:
                lock_in_shares = parse_decimal_token(val)
                continue

        cat_match = _ANCHOR_CAT_PIPE_ROW.match(line.strip())
        if cat_match:
            cat_label = cat_match.group("cat").strip()
            if cat_label.casefold() in {"total", "grand total", "sub total", "sub-total"}:
                continue
            shares = parse_decimal_token(cat_match.group("shares"))
            if shares is None:
                continue
            amt_raw = cat_match.group("amount")
            amt_val: Decimal | None = None
            if amt_raw:
                parsed_amt = parse_inr_amount(amt_raw)
                if parsed_amt is not None:
                    amt_val = parsed_amt[0]
            raw_cat_rows.append((_match_anchor_category(cat_label), shares, amt_val))

    if total_anchor_shares is None:
        # The NSE security-parameters PDF prints the anchor portion inside Issue size.
        match = re.search(r"anchor reservation portion of\s*([0-9][0-9,]*)\s*Equity Shares", text, re.I)
        if match:
            total_anchor_shares = parse_decimal_token(match.group(1))

    if anchor_allotted_shares is None and total_anchor_shares is not None:
        anchor_allotted_shares = total_anchor_shares
    if total_anchor_shares is None and anchor_allotted_shares is not None:
        total_anchor_shares = anchor_allotted_shares

    stated_total = total_anchor_shares
    if raw_cat_rows:
        computed_total = sum((shares for _, shares, _ in raw_cat_rows), Decimal("0"))
        if stated_total is not None and computed_total != stated_total:
            raise Conflict(
                message="Post-anchor category shares do not match stated anchor total",
                details={
                    "code": "CONFLICT",
                    "stated_total": str(stated_total),
                    "computed_total": str(computed_total),
                },
            )
        if stated_total is None:
            stated_total = computed_total
            total_anchor_shares = computed_total
            if anchor_allotted_shares is None:
                anchor_allotted_shares = computed_total

    denom = stated_total if (stated_total is not None and stated_total > Decimal("0")) else None
    category_rows = tuple(
        PostAnchorCategoryRow(
            category=cat,
            shares=shares,
            amount=amt,
            pct_of_anchor=(
                (shares / denom * Decimal("100")).quantize(_QUANT)
                if denom is not None
                else Decimal("0.00")
            ),
        )
        for cat, shares, amt in raw_cat_rows
    )

    has_any_signal = any(
        item is not None
        for item in (
            anchor_price,
            anchor_allotted_shares,
            total_anchor_shares,
            anchor_allocation_value,
            qib_shares_ex_anchor,
            nii_shares,
            retail_shares,
            total_public_shares,
            lock_in_shares,
        )
    ) or bool(category_rows)

    if not has_any_signal:
        raise ExtractionError(
            message="NSE post-anchor data was not found",
            details={"document_id": document_id},
        )

    retrieved_at, stale = snapshot_staleness(document, as_of=as_of)
    return PostAnchorData(
        document_id=document.id,
        issuer_name=issuer_name,
        symbol=symbol,
        anchor_price=anchor_price,
        anchor_allotted_shares=anchor_allotted_shares,
        total_anchor_shares=total_anchor_shares,
        anchor_allocation_value=anchor_allocation_value,
        anchor_allocation_unit=anchor_allocation_unit,
        qib_shares_ex_anchor=qib_shares_ex_anchor,
        nii_shares=nii_shares,
        retail_shares=retail_shares,
        total_public_shares=total_public_shares,
        lock_in_shares=lock_in_shares,
        category_rows=category_rows,
        retrieved_at=retrieved_at,
        is_stale=stale,
    )


def _parse_subscription_row(line: str) -> NseSubscriptionRow | None:
    stripped = line.strip()
    match = _SUB_PIPE_ROW.match(stripped)
    if match:
        cat = _match_sub_category(match.group("cat"))
        if cat is None:
            return None
        offered = parse_decimal_token(match.group("offered"))
        bids = parse_decimal_token(match.group("bids"))
        mult = parse_decimal_token(match.group("mult"))
        if mult is None:
            return None
        return NseSubscriptionRow(
            category=cat,
            offered_shares=offered,
            bid_shares=bids,
            multiple=mult,
        )

    short_match = _SUB_SHORT_PIPE_ROW.match(stripped)
    if short_match:
        cat = _match_sub_category(short_match.group("cat"))
        if cat is None:
            return None
        mult = parse_decimal_token(short_match.group("mult"))
        if mult is None:
            return None
        return NseSubscriptionRow(
            category=cat,
            offered_shares=None,
            bid_shares=None,
            multiple=mult,
        )
    return None


def _match_sub_category(raw: str) -> str | None:
    folded = raw.strip().casefold()
    for needle, canonical in _SUB_CATEGORIES:
        if needle in folded:
            return canonical
    return None


def _match_anchor_category(raw: str) -> str:
    folded = raw.strip().casefold()
    for needle, canonical in _ANCHOR_CATEGORIES:
        if needle in folded:
            return canonical
    return "OTHER"
