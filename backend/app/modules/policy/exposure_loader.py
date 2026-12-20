"""
Capital Market Limits and Exposure summary parser (Unit 4, function 4.11).

Reads the exposure PPTX table and footnote via read_office_document,
ignores empty rows without zero-filling, parses exposure amount and
as-on date, and computes derived net worth labelled explicitly as derived.
"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
import re
from typing import Any, Callable, Protocol, runtime_checkable

from app.core.enums import ExceptionType
from app.core.exceptions import ExtractionError
from app.core.numeric import parse_indian_number
from app.modules.policy.models import ExposureSummary


@dataclass(frozen=True)
class OfficeTable:
    """Normalised table extracted from an Office document slide/sheet."""

    headers: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]


@dataclass(frozen=True)
class OfficeSlide:
    """Slide or sheet content extracted by read_office_document."""

    tables: tuple[OfficeTable, ...] = ()
    text_blocks: tuple[str, ...] = ()
    footnotes: tuple[str, ...] = ()


@dataclass(frozen=True)
class OfficeDocument:
    """Office document payload returned by read_office_document."""

    document_id: str
    slides: tuple[OfficeSlide, ...] = ()


@runtime_checkable
class OfficeDocumentReader(Protocol):
    """Protocol matching Unit 7's read_office_document reader."""

    def read_office_document(self, document_id: str) -> OfficeDocument | dict[str, Any]:
        """Read tables and text from an Office document."""
        ...


_PERCENT_RE = re.compile(r"([+-]?\d+(?:,\d+)*(?:\.\d+)?)\s*%")
_AMOUNT_CR_RE = re.compile(
    r"(?:INR|Rs\.?|₹)?\s*([0-9][0-9,]*(?:\.\d+)?)\s*(?:crore|cr\.?)",
    re.IGNORECASE,
)
_DATE_PATTERNS = (
    (re.compile(r"\b([A-Za-z]{3,9}\s+\d{1,2},\s+\d{4})\b", re.IGNORECASE),
     ("%B %d, %Y", "%b %d, %Y")),
    (re.compile(r"\b(\d{4}-\d{2}-\d{2})\b"), ("%Y-%m-%d",)),
    (
        re.compile(
            r"\b(\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})\b",
            re.IGNORECASE,
        ),
        ("%d %B %Y", "%d %b %Y"),
    ),
    (
        re.compile(
            r"\b(\d{1,2}-[A-Za-z]{3,9}-\d{4})\b",
            re.IGNORECASE,
        ),
        ("%d-%b-%Y", "%d-%B-%Y"),
    ),
    (re.compile(r"\b(\d{1,2}/\d{2}/\d{4})\b"), ("%d/%m/%Y",)),
)


def _normalise_header(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().casefold())


def _is_empty_cell(text: str) -> bool:
    cleaned = text.strip()
    return cleaned == "" or cleaned in {"-", "–", "—", "NA", "N/A"}


def _parse_percent_cell(text: str, label: str) -> Decimal:
    match = _PERCENT_RE.search(text)
    if not match:
        raise ExtractionError(
            f"Could not parse percentage in {label}: {text!r}"
        )
    parsed = parse_indian_number(match.group(1))
    if not isinstance(parsed, Decimal):
        raise ExtractionError(f"Invalid percentage value in {label}: {text!r}")
    return parsed


def _parse_footnote(footnotes: list[str]) -> tuple[Decimal, date]:
    if not footnotes:
        raise ExtractionError(
            "Exposure summary footnote with amount and as-on date is missing"
        )

    combined = "\n".join(footnotes)
    amount_match = _AMOUNT_CR_RE.search(combined)
    if not amount_match:
        raise ExtractionError(
            "Exposure amount in INR crore not found in exposure summary footnote"
        )

    parsed_amount = parse_indian_number(amount_match.group(1))
    if not isinstance(parsed_amount, Decimal):
        raise ExtractionError("Invalid exposure amount in footnote")

    parsed_date: date | None = None
    for pattern, formats in _DATE_PATTERNS:
        match = pattern.search(combined)
        if match:
            raw_date = match.group(1)
            for fmt in formats:
                try:
                    parsed_date = datetime.strptime(raw_date, fmt).date()
                    break
                except ValueError:
                    continue
        if parsed_date is not None:
            break

    if parsed_date is None:
        raise ExtractionError(
            "As-on date not found in exposure summary footnote"
        )

    return parsed_amount, parsed_date


def _coerce_office_document(raw_doc: Any, document_id: str) -> OfficeDocument:
    if isinstance(raw_doc, OfficeDocument):
        return raw_doc

    if hasattr(raw_doc, "slides") and not isinstance(raw_doc, dict):
        slides: list[OfficeSlide] = []
        for raw_slide in getattr(raw_doc, "slides", ()):
            tables = tuple(
                OfficeTable(
                    headers=tuple(str(h) for h in getattr(t, "headers", ())),
                    rows=tuple(
                        tuple(str(c) for c in row) for row in getattr(t, "rows", ())
                    ),
                )
                for t in getattr(raw_slide, "tables", ())
            )
            text_blocks = tuple(str(x) for x in getattr(raw_slide, "text_blocks", ()))
            footnotes = tuple(str(x) for x in getattr(raw_slide, "footnotes", ()))
            slides.append(
                OfficeSlide(
                    tables=tables,
                    text_blocks=text_blocks,
                    footnotes=footnotes,
                )
            )
        return OfficeDocument(
            document_id=str(getattr(raw_doc, "document_id", document_id)),
            slides=tuple(slides),
        )

    if isinstance(raw_doc, dict):
        slides: list[OfficeSlide] = []
        for raw_slide in raw_doc.get("slides", ()):
            tables = tuple(
                OfficeTable(
                    headers=tuple(str(h) for h in t.get("headers", ())),
                    rows=tuple(
                        tuple(str(c) for c in row) for row in t.get("rows", ())
                    ),
                )
                for t in raw_slide.get("tables", ())
            )
            text_blocks = tuple(str(x) for x in raw_slide.get("text_blocks", ()))
            footnotes = tuple(str(x) for x in raw_slide.get("footnotes", ()))
            slides.append(
                OfficeSlide(
                    tables=tables,
                    text_blocks=text_blocks,
                    footnotes=footnotes,
                )
            )
        return OfficeDocument(
            document_id=str(raw_doc.get("document_id", document_id)),
            slides=tuple(slides),
        )

    raise ExtractionError(
        f"Unsupported office document structure from reader for {document_id!r}"
    )


def _find_exposure_table(
    doc: OfficeDocument,
) -> tuple[OfficeTable, dict[str, int], OfficeSlide]:
    for slide in doc.slides:
        for table in slide.tables:
            header_map = {
                _normalise_header(h): idx for idx, h in enumerate(table.headers)
            }
            col_indices: dict[str, int] = {}

            for norm_h, idx in header_map.items():
                if "s. no" in norm_h or "sno" in norm_h or norm_h == "s no":
                    col_indices["sno"] = idx
                elif "exposure details" in norm_h:
                    col_indices["details"] = idx
                elif "regulatory" in norm_h:
                    col_indices["regulatory"] = idx
                elif "internal" in norm_h:
                    col_indices["internal"] = idx
                elif "utilisation" in norm_h or "utilization" in norm_h:
                    col_indices["utilisation"] = idx

            if {"details", "regulatory", "internal", "utilisation"}.issubset(
                col_indices.keys()
            ):
                return table, col_indices, slide

    raise ExtractionError(
        "Unknown exposure summary layout: required columns not found"
    )


def _default_read_office_document(document_id: str) -> Any:
    try:
        from app.modules.parsing.readers import read_office_document  # type: ignore
    except ImportError as exc:
        raise ExtractionError(
            "Office document reader (Unit 7) is not available; pass reader explicitly"
        ) from exc
    return read_office_document(document_id)


def parse_exposure_summary(
    document_id: str,
    reader: OfficeDocumentReader | Callable[[str], Any] | None = None,
) -> ExposureSummary:
    """
    Parse the Capital Market Limits and Exposure slide via read_office_document.

    Empty rows (such as rows 2, 3, or blank total rows) are ignored and never
    zero-filled. Derived net worth = exposure / (utilisation / 100) is labelled
    explicitly as derived.
    """

    if not isinstance(document_id, str) or not document_id.strip():
        raise ExtractionError("document_id must be a non-empty string")

    if reader is None:
        raw_doc = _default_read_office_document(document_id)
    elif isinstance(reader, OfficeDocumentReader):
        raw_doc = reader.read_office_document(document_id)
    elif callable(reader):
        raw_doc = reader(document_id)
    else:
        raise TypeError("reader must be OfficeDocumentReader, callable, or None")

    doc = _coerce_office_document(raw_doc, document_id)
    table, cols, slide = _find_exposure_table(doc)

    active_rows: list[tuple[str, Decimal, Decimal, Decimal]] = []
    ignored_empty_rows = 0

    for row in table.rows:
        if len(row) < len(table.headers):
            padded = tuple(row) + ("",) * (len(table.headers) - len(row))
        else:
            padded = tuple(row)

        details_cell = padded[cols["details"]].strip()
        reg_cell = padded[cols["regulatory"]].strip()
        int_cell = padded[cols["internal"]].strip()
        util_cell = padded[cols["utilisation"]].strip()

        # Ignore empty rows and empty/dash Total rows without zero-filling.
        is_total_empty = (
            details_cell.casefold() == "total"
            and _is_empty_cell(reg_cell)
            and _is_empty_cell(int_cell)
            and _is_empty_cell(util_cell)
        )
        all_value_cells_empty = (
            _is_empty_cell(details_cell)
            and _is_empty_cell(reg_cell)
            and _is_empty_cell(int_cell)
            and _is_empty_cell(util_cell)
        )
        only_sno_present = (
            _is_empty_cell(details_cell)
            and _is_empty_cell(reg_cell)
            and _is_empty_cell(int_cell)
            and _is_empty_cell(util_cell)
        )
        if is_total_empty or all_value_cells_empty or only_sno_present:
            ignored_empty_rows += 1
            continue

        if _is_empty_cell(details_cell):
            raise ExtractionError("Exposure row missing Exposure details")

        reg_pct = _parse_percent_cell(reg_cell, "Limits Regulatory")
        int_pct = _parse_percent_cell(int_cell, "Limits Internal")
        util_pct = _parse_percent_cell(util_cell, "Limit utilisation status")
        active_rows.append((details_cell, reg_pct, int_pct, util_pct))

    if not active_rows:
        raise ExtractionError("No populated exposure rows found in table")

    exposure_details, reg_pct, int_pct, util_pct = active_rows[0]

    footnotes = list(slide.footnotes) + list(slide.text_blocks)
    current_exposure, as_on_date = _parse_footnote(footnotes)

    if util_pct <= Decimal("0"):
        raise ExtractionError("Limit utilisation percentage must be positive")

    derived_net_worth = current_exposure / (util_pct / Decimal("100"))

    return ExposureSummary(
        document_id=document_id,
        exposure_details=exposure_details,
        current_exposure=current_exposure,
        as_on_date=as_on_date,
        regulatory_limit_percent=reg_pct,
        internal_limit_percent=int_pct,
        limit_utilisation_percent=util_pct,
        derived_net_worth=derived_net_worth,
        ignored_empty_rows=ignored_empty_rows,
    )


def check_net_worth_vs_derived(
    exposure: ExposureSummary,
    reviewer_net_worth: Decimal,
    tolerance_percent: Decimal = Decimal("1"),
) -> dict[str, Any] | None:
    """
    Detect material divergence between reviewer-entered net worth and the
    exposure slide's implied net worth, returning a CONFLICT exception descriptor.
    """

    if not isinstance(reviewer_net_worth, Decimal):
        raise TypeError("reviewer_net_worth must be Decimal")
    if reviewer_net_worth <= Decimal("0"):
        return None

    diff = abs(exposure.derived_net_worth - reviewer_net_worth)
    pct_diff = (diff / reviewer_net_worth) * Decimal("100")
    if pct_diff > tolerance_percent:
        return {
            "exception_type": ExceptionType.CONFLICT.value,
            "materiality": "HIGH",
            "field_key": "net_worth",
            "reviewer_net_worth": reviewer_net_worth,
            "derived_net_worth": exposure.derived_net_worth,
            "as_on_date": exposure.as_on_date.isoformat(),
            "reason": (
                f"Reviewer net worth ({reviewer_net_worth} cr) differs from "
                f"exposure-derived net worth ({exposure.derived_net_worth:.2f} cr "
                f"as on {exposure.as_on_date.isoformat()})"
            ),
        }
    return None
