"""Shared exception report for API, spreadsheet and document renderers."""
from dataclasses import dataclass

from sqlalchemy import select

from app.db.models.exception import ExceptionResolutionModel
from app.db.repositories.exception_repo import ExceptionRepository

_GROUPS = (
    ("MISSING_FIELD", "Missing fields"),
    ("CONFLICT", "Conflicting values"),
    ("STALE_DATA", "Stale market data"),
    ("UNSUPPORTED_CALC", "Unsupported calculations"),
    ("LOW_CONFIDENCE", "Low confidence"),
    ("POLICY_BREACH", "Policy breaches"),
    ("REGULATORY_BREACH", "Regulatory breaches"),
    ("REG_UNCERTAINTY", "Regulatory uncertainty"),
    ("REG_SOURCE_STALE", "Regulatory source staleness"),
    ("PLAUSIBILITY", "Plausibility"),
    ("SOURCE_QUALITY", "Source quality"),
)


@dataclass(frozen=True)
class ReportRow:
    exception_id: str
    type: str
    field_key: str
    period: str
    severity: str | None
    materiality: str | None
    message: str
    values: tuple
    sources: tuple
    status: str
    reviewer_decision: dict | None


@dataclass(frozen=True)
class ReportSection:
    type: str
    heading: str
    rows: tuple[ReportRow, ...]


@dataclass(frozen=True)
class ExceptionReport:
    case_id: str
    version: str | int
    sections: tuple[ReportSection, ...]


def build_exception_report(case_id, version, *, session):
    exceptions = ExceptionRepository(session).list_by_case(case_id)
    ids = [e.id for e in exceptions]
    decisions = {}
    if ids:
        for r in session.scalars(select(ExceptionResolutionModel).where(
                ExceptionResolutionModel.exception_id.in_(ids)).order_by(
                ExceptionResolutionModel.resolved_at, ExceptionResolutionModel.id)):
            decisions[r.exception_id] = {"selected_value": r.selected_value,
                "selected_source": r.selected_source, "rationale": r.rationale,
                "reviewer_id": r.reviewer_id, "resolved_at": r.resolved_at.isoformat()}
    headings = dict(_GROUPS)
    order = {key: i for i, (key, _) in enumerate(_GROUPS)}
    tiers = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 1, "NON_CRITICAL": 2, "LOW": 2, None: 3}
    def sort_key(e):
        return (order.get(e.type, len(order)), e.type,
                tiers.get(e.severity, 3), tiers.get(e.materiality, 3), e.field_key, e.period_label)
    groups = {}
    for e in sorted(exceptions, key=sort_key):
        refs = tuple(e.source_refs_json or ())
        details = e.details_json or {}
        values = tuple(r.get("value") for r in refs if isinstance(r, dict) and r.get("value") is not None)
        if not values and "value" in details:
            values = (details["value"],)
        groups.setdefault(e.type, []).append(ReportRow(e.id, e.type, e.field_key,
            e.period_label, e.severity, e.materiality, e.message, values, refs, e.status,
            decisions.get(e.id)))
    return ExceptionReport(case_id, version, tuple(ReportSection(k, headings.get(k, k), tuple(v))
                                                   for k, v in groups.items()))
