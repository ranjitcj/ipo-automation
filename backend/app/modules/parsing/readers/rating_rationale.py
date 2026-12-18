"""Rating rationale reader with licensed-content export guard (Unit 7.11)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from sqlalchemy.orm import Session

from app.core.exceptions import ExtractionError
from app.modules.parsing.readers._pages import load_document, load_page_texts
from app.modules.parsing.readers._text_utils import parse_indian_date, split_key_value


_AGENCY_MAP: tuple[tuple[str, str], ...] = (
    ("crisil", "CRISIL"),
    ("icra", "ICRA"),
    ("care", "CARE"),
    ("india ratings", "IND"),
    ("ind-ra", "IND"),
    ("brickwork", "BWR"),
    ("bwr", "BWR"),
    ("acuite", "ACUITE"),
)

_GRADE_RE = re.compile(
    r"(?:(?:CRISIL|ICRA|CARE|IND|BWR|ACUITE)\s+)?\b(AAA|AA\+|AA-|AA|A\+|A-|A|BBB\+|BBB-|BBB|BB\+|BB-|BB|B\+|B-|B|C|D)(?![A-Za-z0-9+-])"
    r"(?:\s*/\s*(Stable|Positive|Negative|Watch|Developing))?",
    re.IGNORECASE,
)

_OUTLOOK_RE = re.compile(
    r"\b(Stable|Positive|Negative|Watch|Developing)\b",
    re.IGNORECASE,
)

_ACTION_RE = re.compile(
    r"\b(Reaffirmed|Assigned|Upgraded|Downgraded|Withdrawn|Placed on Watch)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ParsedRatingRationale:
    document_id: str
    agency: str
    rating: str
    outlook: str
    action: str
    rating_date: date | None
    rating_kind: str | None
    source_page: int | None
    licensed: bool
    quoted_text: str | None = None
    raw_text: str | None = None


def parse_rating_rationale(
    session: Session,
    document_id: str,
) -> ParsedRatingRationale:
    """Extract agency, rating, outlook, action, date, and kind without storing licensed body text."""
    document = load_document(session, document_id)
    pages = load_page_texts(session, document_id)
    if not pages or not any(page_text.strip() for _, page_text in pages):
        raise ExtractionError(
            message="Rating rationale document has no readable text",
            details={"document_id": document_id},
        )

    licensed = bool(getattr(document, "license_restricted", True))
    agency = ""
    rating = ""
    outlook = ""
    action = ""
    rating_date: date | None = None
    rating_kind: str | None = None
    source_page: int | None = None
    quoted_text: str | None = None

    for page_no, page_text in pages:
        for line in page_text.splitlines():
            kv = split_key_value(line)
            if kv is not None:
                key, val = kv
                if key in {"agency", "rating agency", "credit rating agency"}:
                    agency = _detect_agency(val) or val.strip()
                    source_page = source_page or page_no
                    continue
                if key in {"rating", "credit rating", "long term rating", "long-term rating", "issuer rating"}:
                    if "issuer" in key and rating_kind is None:
                        rating_kind = "issuer_long_term"
                    grade, inline_outlook = _extract_grade_and_outlook(val)
                    if grade:
                        rating = grade
                        source_page = source_page or page_no
                    if inline_outlook and not outlook:
                        outlook = inline_outlook
                    if not agency:
                        agency = _detect_agency(val) or agency
                    continue
                if key in {"outlook", "rating outlook"}:
                    out_match = _OUTLOOK_RE.search(val)
                    if out_match:
                        outlook = out_match.group(1).capitalize()
                        source_page = source_page or page_no
                    continue
                if key in {"action", "rating action"}:
                    act_match = _ACTION_RE.search(val)
                    action = act_match.group(1).capitalize() if act_match else val.strip()
                    continue
                if key in {"rating date", "date"}:
                    parsed_dt = parse_indian_date(val)
                    if parsed_dt is not None:
                        rating_date = parsed_dt
                    continue
                if key in {"rating kind", "instrument", "facility", "type"}:
                    detected_kind = _detect_rating_kind(val)
                    if detected_kind is not None:
                        rating_kind = detected_kind
                    elif rating_kind is None:
                        quoted_text = val[:160]
                    continue

            if not agency:
                found_agency = _detect_agency(line)
                if found_agency:
                    agency = found_agency
                    source_page = source_page or page_no
            if not rating:
                grade, inline_outlook = _extract_grade_and_outlook(line)
                if grade:
                    rating = grade
                    source_page = source_page or page_no
                    if inline_outlook and not outlook:
                        outlook = inline_outlook
            if not outlook and ("outlook" in line.casefold()):
                out_match = _OUTLOOK_RE.search(line)
                if out_match:
                    outlook = out_match.group(1).capitalize()
            if not action:
                act_match = _ACTION_RE.search(line)
                if act_match:
                    action = act_match.group(1).capitalize()
            if rating_date is None and ("date" in line.casefold() or "rationale" in line.casefold()):
                parsed_dt = parse_indian_date(line)
                if parsed_dt is not None:
                    rating_date = parsed_dt
            if rating_kind is None:
                detected_kind = _detect_rating_kind(line)
                if detected_kind is not None:
                    rating_kind = detected_kind
                    if detected_kind != "issuer_long_term" and quoted_text is None:
                        quoted_text = line.strip()[:160]

    if not agency and not rating:
        raise ExtractionError(
            message="Rating rationale metadata could not be extracted",
            details={"document_id": document_id},
        )

    if rating_kind is None and rating:
        quoted_text = quoted_text or f"{agency} {rating}/{outlook}".strip(" /")

    raw_text = None if licensed else "\n".join(p for _, p in pages)
    return ParsedRatingRationale(
        document_id=document.id,
        agency=agency,
        rating=rating,
        outlook=outlook,
        action=action,
        rating_date=rating_date,
        rating_kind=rating_kind,
        source_page=source_page,
        licensed=licensed,
        quoted_text=quoted_text,
        raw_text=raw_text,
    )


def _detect_agency(text: str) -> str | None:
    folded = text.casefold()
    for needle, canonical in _AGENCY_MAP:
        if needle in folded:
            return canonical
    return None


def _extract_grade_and_outlook(text: str) -> tuple[str, str]:
    match = _GRADE_RE.search(text)
    if not match:
        return "", ""
    grade = match.group(1).upper()
    outlook = match.group(2).capitalize() if match.group(2) else ""
    return grade, outlook


def _detect_rating_kind(text: str) -> str | None:
    folded = text.casefold()
    if "issuer" in folded and ("long-term" in folded or "long term" in folded or "rating" in folded):
        return "issuer_long_term"
    if any(term in folded for term in ("bank loan", "bank facilit", "cash credit", "term loan", "ncd", "debenture")):
        return "facility"
    return None
