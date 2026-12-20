"""Central exception lifecycle and auditable, conservative automatic closure."""
import json

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.clock import utc_now
from app.core.enums import ExceptionType
from app.core.exceptions import ValidationFailed
from app.db.models.document import DocumentModel
from app.db.models.exception import ExceptionModel
from app.db.repositories.audit_repo import AuditRepository
from app.db.repositories.exception_repo import ExceptionRepository

_VOLATILE = {"run_id", "validation_run_id", "timestamp", "checked_at", "field_id"}


def _stable(value):
    if isinstance(value, dict):
        return {str(k): _stable(v) for k, v in value.items() if k not in _VOLATILE}
    if isinstance(value, (tuple, list)):
        return [_stable(v) for v in value]
    return value


def _signature(message, severity, materiality, details, refs):
    # Source order has no bearing on whether the underlying inputs changed.
    refs = sorted((json.dumps(_stable(r), sort_keys=True, default=str) for r in refs))
    return json.dumps([message, severity, materiality, _stable(details), refs],
                      sort_keys=True, default=str)


def raise_exception(case_id, type, severity, field_key, period, details, source_refs, *,
                    session, message=None, materiality=None, actor="pipeline"):
    kind = type.value if isinstance(type, ExceptionType) else str(type).upper()
    if kind not in {e.value for e in ExceptionType}:
        raise ValidationFailed("Unknown exception type", {"type": kind})
    message = message or f"{kind.replace('_', ' ').title()}: {field_key} ({period})"
    details = json.loads(json.dumps(details or {}, default=str))
    refs = json.loads(json.dumps(source_refs or [], default=str))
    stmt = select(ExceptionModel).where(ExceptionModel.case_id == case_id,
        ExceptionModel.type == kind, ExceptionModel.field_key == field_key,
        ExceptionModel.period_label == period).with_for_update()
    existing = session.scalars(stmt).first()
    if existing:
        severity = severity if severity is not None else existing.severity
        materiality = materiality if materiality is not None else existing.materiality
        same = _signature(existing.message, existing.severity, existing.materiality,
                          existing.details_json, existing.source_refs_json) == _signature(
                          message, severity, materiality, details, refs)
        if same and existing.status != "AUTO_CLOSED":
            return existing
    try:
        with session.begin_nested():
            row = ExceptionRepository(session).upsert(case_id=case_id, type=kind,
                field_key=field_key, period_label=period, message=message, severity=severity,
                materiality=materiality, details=details, source_refs=refs)
    except IntegrityError:
        # A concurrent insert may have won the unique-key race.
        if session.scalars(stmt).first() is None:
            raise
        return raise_exception(case_id, kind, severity, field_key, period, details, refs,
                               session=session, message=message, materiality=materiality, actor=actor)
    AuditRepository(session).append(case_id=case_id, actor=actor, action="EXCEPTION_RAISED",
        entity="exception", entity_id=row.id, after={"type": kind, "field_key": field_key,
        "period": period, "status": row.status, "reopened": bool(existing)})
    return row


def auto_close_if_cleared(case_id, *, session, now=None):
    from decimal import Decimal
    from app.modules.validation.repository import load_evidence
    from app.modules.validation.conflicts import conflicts_for
    from app.modules.validation.staleness import stale_findings

    now = now or utc_now()
    evidence = load_evidence(session, case_id)
    conflicts = {(c.field_key, c.period) for c in conflicts_for(evidence)}
    from app.modules.workflow.document_details import effective_document
    docs = {d.id: effective_document(d, session) for d in session.scalars(
        select(DocumentModel).where(DocumentModel.case_id == case_id))}
    stale = {(s.field_key, s.period) for s in stale_findings(evidence, docs, now)}
    closed = []
    for row in ExceptionRepository(session).list_by_case(case_id):
        if row.status != "OPEN" or row.type == "CONFLICT":
            continue
        key = (row.field_key, row.period_label)
        entries = [e for e in evidence if (e.field_key, e.period) == key and e.value is not None
                   and e.status in {"verified", "extracted_unverified"}]
        if not entries or key in conflicts:
            continue
        reason = None
        if row.type == "MISSING_FIELD":
            reason = "The field now has cited evidence"
        elif row.type == "LOW_CONFIDENCE" and all(e.status == "verified" for e in entries):
            reason = "Current evidence was verified by a reviewer"
        elif row.type == "STALE_DATA" and key not in stale and all(e.document_id in docs for e in entries):
            reason = "Current source data is within the freshness limit"
        if reason:
            row.status = "AUTO_CLOSED"
            row.details_json = {**row.details_json, "auto_close_reason": reason}
            session.flush()
            AuditRepository(session).append(case_id=case_id, actor="pipeline",
                action="EXCEPTION_AUTO_CLOSED", entity="exception", entity_id=row.id,
                after={"status": row.status, "reason": reason})
            closed.append(row)
    return closed


class ExceptionWriter:
    """Adapter for existing pipeline stages using repository-style arguments."""
    def __init__(self, session):
        self.session = session

    def upsert(self, *, case_id, type, field_key, period_label, message,
               severity=None, materiality=None, details=None, source_refs=None):
        return raise_exception(case_id, type, severity, field_key, period_label,
            details, source_refs, session=self.session, message=message, materiality=materiality)


def record_calculation_exceptions(case_id, metrics, *, session):
    for metric in metrics:
        if metric.status != "BLOCKED":
            continue
        refs = [{"document_id": i.source_file_id, "page": i.source_page,
                 "value": str(i.value)} for i in metric.inputs]
        raise_exception(case_id, "UNSUPPORTED_CALC", "HIGH", metric.formula_id,
            metric.period.label, {"reason_code": metric.reason_code}, refs, session=session,
            message=f"Calculation blocked: {metric.formula_id} ({metric.reason_code})")


def record_policy_exceptions(case_id, results, *, session):
    for result in results:
        kinds = []
        if result.raises_policy_breach:
            kinds.append(("POLICY_BREACH", result.reason))
        if "STALE" in result.flags:
            kinds.append(("STALE_DATA", "Stale snapshot flagged during policy check"))
        if "NET_WORTH_DERIVED_CONFLICT" in result.flags:
            kinds.append(("CONFLICT", str(result.details.get("net_worth_conflict_reason", ""))))
        refs = [{"document_id": i.source_file_id, "page": i.source_page,
                 "value": str(i.value)} for i in result.input_lineage]
        for kind, reason in kinds:
            raise_exception(case_id, kind, "HIGH", result.rule_id, "N/A",
                {"clause_ref": result.clause_ref, "reason": reason}, refs, session=session,
                message=f"Policy {result.rule_id}: {reason}")
