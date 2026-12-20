"""Anchor allocation concentration and provisional reservation checks."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select

from app.core.exceptions import Conflict, ExtractionError
from app.db.models.document import DocumentModel
from app.db.models.override import CaseInputModel
from app.modules.parsing.readers.anchor_allocation import (
    DEFAULT_CATEGORY_RULES, parse_anchor_allocation,
)
from app.modules.exception_report.service import raise_exception

D = Decimal
CATEGORY_RULES = DEFAULT_CATEGORY_RULES + (
    ("pension", "PENSION"), ("insurer", "INSURER"), ("insurance", "INSURER"),
)
RESERVATION_BASIS = "Deck citation of ICDR amendment, pending RHP/GID confirmation"


@dataclass(frozen=True)
class CategoryAllocation:
    category: str
    investors: int
    schemes: int
    shares: Decimal
    percent: Decimal


@dataclass(frozen=True)
class ReservationCheck:
    category: str
    actual: Decimal
    minimum: Decimal
    status: str


@dataclass(frozen=True)
class SchemeConcentration:
    investor: str
    schemes: int
    percent: Decimal


@dataclass(frozen=True)
class AnchorPanel:
    status: str
    categories: tuple = ()
    top_five_percent: Decimal | None = None
    scheme_counts: tuple = ()
    reservation_checks: tuple = ()
    expiry_30: date | str = "Pending allotment date"
    expiry_90: date | str = "Pending allotment date"
    source_document_id: str | None = None
    reservation_basis: str = RESERVATION_BASIS


def build_anchor_panel(allocation, allotment_date=None, *, document_id=None, tolerance=D("0.01")):
    total = allocation.stated_total
    if total <= 0 or sum((r.shares for r in allocation.rows), D(0)) != total:
        raise Conflict(message="Anchor share total does not match the stated total")
    grouped = defaultdict(list)
    investors = defaultdict(lambda: D(0))
    for row in allocation.rows:
        grouped[row.category].append(row)
        investors[row.investor_name.strip().casefold()] += row.shares
    categories = tuple(CategoryAllocation(k, len({r.investor_name for r in rows}),
        sum(r.schemes_count for r in rows), sum((r.shares for r in rows), D(0)),
        (sum((r.shares for r in rows), D(0)) * 100 / total).quantize(D(".01")))
        for k, rows in sorted(grouped.items()))
    if abs(sum((c.percent for c in categories), D(0)) - 100) > tolerance:
        raise Conflict(message="Anchor percentages do not sum to 100")
    raw = {k: sum((r.shares for r in rows), D(0)) * 100 / total for k, rows in grouped.items()}
    mf = raw.get("MF", D(0))
    insurance = sum((raw.get(k, D(0)) for k in ("LIFE_INSURER", "INSURER", "PENSION")), D(0))
    def check(name, actual, minimum):
        actual = actual.quantize(D(".01"))
        return ReservationCheck(name, actual, D(minimum), "MEETS" if actual >= D(minimum) else "DOES_NOT_MEET")
    checks = (check("reserved total", mf + insurance, "40"),
              check("mutual funds", mf, "33.33"),
              check("insurers and pensions", insurance, "6.67"))
    top = (sum(sorted(investors.values(), reverse=True)[:5], D(0)) * 100 / total).quantize(D(".01"))
    scheme_counts = defaultdict(int)
    for r in allocation.rows:
        scheme_counts[r.investor_name] += r.schemes_count
    scheme_total = sum(scheme_counts.values())
    schemes = tuple(SchemeConcentration(name, count,
        (D(count) * 100 / scheme_total).quantize(D(".01")) if scheme_total else D(0))
        for name, count in sorted(scheme_counts.items(), key=lambda x: (-x[1], x[0])))
    return AnchorPanel("READY", categories, top, schemes, checks,
        allotment_date + timedelta(days=30) if allotment_date else "Pending allotment date",
        allotment_date + timedelta(days=90) if allotment_date else "Pending allotment date", document_id)


def compute_anchor_panel(case_id, *, session, allotment_date=None):
    docs = list(session.scalars(select(DocumentModel).where(DocumentModel.case_id == case_id,
        DocumentModel.doc_type == "ANCHOR_LETTER", DocumentModel.reference_only.is_(False))
        .order_by(DocumentModel.version_no.desc(), DocumentModel.ingested_at.desc())))
    from app.modules.workflow.document_lifecycle import active_documents
    docs = active_documents(session, case_id, docs)
    if not docs:
        return AnchorPanel("NOT_EVALUATED")
    doc = docs[0]
    if allotment_date is None:
        entry = session.scalars(select(CaseInputModel).where(CaseInputModel.case_id == case_id,
            CaseInputModel.input_key == "allotment_date").order_by(CaseInputModel.version.desc(),
            CaseInputModel.created_at.desc())).first()
        if entry and isinstance(entry.value_json, str):
            try:
                allotment_date = date.fromisoformat(entry.value_json)
            except ValueError:
                allotment_date = None
    try:
        allocation = parse_anchor_allocation(session, doc.id, category_map=CATEGORY_RULES)
        return build_anchor_panel(allocation, allotment_date, document_id=doc.id)
    except Conflict as exc:
        raise_exception(case_id, "CONFLICT", "HIGH", "anchor_allocation", "N/A",
            {"reason": str(exc), **getattr(exc, "details", {})},
            [{"document_id": doc.id, "location": "anchor allocation table"}], session=session,
            message="Anchor allocation totals do not reconcile")
        return AnchorPanel("CONFLICT", source_document_id=doc.id)
    except ExtractionError:
        return AnchorPanel("NOT_EVALUATED", source_document_id=doc.id)
