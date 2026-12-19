"""Validate stored evidence and publish findings for the exception service."""
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from uuid import uuid4

from sqlalchemy import select
import yaml

from app.core.clock import utc_now
from app.db.models.document import DocumentModel
from app.db.models.metric import CalculatedMetricModel
from app.db.models.field import ExtractedFieldModel
from app.db.repositories.audit_repo import AuditRepository
from app.modules.exception_report.service import ExceptionWriter
from app.modules.exception_report.catalogue import load_reporting_catalogue
from app.db.repositories.field_repo import FieldRepository
from app.modules.extraction.planner import DEFAULT_CATALOGUE
from app.modules.validation.arithmetic import arithmetic_findings, period_flags
from app.modules.validation.config import load_rules
from app.modules.validation.conflicts import conflicts_for
from app.modules.validation.materiality import materiality_tier
from app.modules.validation.models import Finding
from app.modules.validation.plausibility import check_plausibility, check_relations
from app.modules.validation.repository import load_evidence
from app.modules.validation.staleness import stale_findings


@dataclass(frozen=True)
class ValidationReport:
    run_id: str
    counts: dict[str, int]
    findings: tuple[Finding, ...]
    period_flags: tuple
    arithmetic: tuple
    verified_field_ids: tuple[str, ...]
    stale_metric_ids: tuple[str, ...]
    reference_defects: tuple = ()
    reconciliations: tuple = ()


def _source_ref(e):
    return {"field_id": e.field_id, "document_id": e.document_id, "page": e.page,
            "value": str(e.value) if e.value is not None else None,
            "unit": e.unit, "document_type": e.document_type, "basis": e.basis}


def _policy_inputs():
    from pathlib import Path
    path = Path(__file__).resolve().parents[2] / "config_data" / "policy" / "au_bank_v1.yaml"
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return {key for rules in raw.get("rule_sets", {}).values()
            for rule in rules for key in rule.get("required_inputs", [])}


def metric_definition_findings(metrics, *, rules=None):
    """Check the governing PAT margin denominator and reported result."""
    rules = rules or load_rules()
    result = []
    for metric in metrics:
        if metric.formula_id != "pat_margin" or metric.result is None:
            continue
        inputs = metric.inputs_json or []
        by_key = {i.get("field_key"): i for i in inputs}
        wrong = "total_income" in by_key and "revenue_from_operations" not in by_key
        expected = None
        try:
            pat = by_key["profit_after_tax"]
            rev = by_key["revenue_from_operations"]
            from app.core.units import normalize_unit
            numerator = Decimal(str(pat["value"]))
            denominator = normalize_unit(Decimal(str(rev["value"])), rev["unit"], pat["unit"])
            if denominator > 0:
                expected = numerator / denominator * 100
                wrong |= abs(Decimal(metric.result) - expected) > Decimal(rules["arithmetic_tolerance"])
        except (KeyError, ValueError, InvalidOperation):
            pass
        if wrong:
            result.append(Finding("UNSUPPORTED_CALC", "pat_margin", metric.period_label, "HIGH",
                "PAT margin must use revenue from operations",
                {"metric_id": metric.id, "expected": str(expected) if expected is not None else None,
                 "actual": str(metric.result)}))
    return result


def validate_case(case_id, *, session, now=None, catalogue=None, rules=None, policy_inputs=None,
                  validated_document_ids=()):
    now = now or utc_now()
    rules = rules or load_rules()
    catalogue = catalogue or load_reporting_catalogue(DEFAULT_CATALOGUE)
    policy_inputs = _policy_inputs() if policy_inputs is None else set(policy_inputs)
    policy_inputs = {catalogue.resolve_key(k) or k for k in policy_inputs}
    evidence = load_evidence(session, case_id)
    documents = {d.id: d for d in session.scalars(select(DocumentModel).where(DocumentModel.case_id == case_id))}
    metrics = list(session.scalars(select(CalculatedMetricModel).where(CalculatedMetricModel.case_id == case_id)))
    findings = []
    check_errors = []
    def run_check(name, fn, fallback):
        try:
            return fn()
        except Exception as exc:
            check_errors.append(Finding("UNSUPPORTED_CALC", name, "N/A", "HIGH",
                "Validation check could not run", {"error_type": type(exc).__name__}))
            return fallback
    for c in run_check("conflicts", lambda: conflicts_for(evidence, rules=rules, catalogue=catalogue), []):
        tier = materiality_tier(c, catalogue, policy_inputs, rules=rules)
        findings.append(Finding("CONFLICT", c.field_key, c.period, tier,
            "Sources disagree; reviewer resolution required",
            {"basis": c.basis, "ranks": list(c.ranks), "suggested_source": c.suggested_source,
             "relative_gap": str(c.relative_gap) if c.relative_gap is not None else None}, c.sources))
    arithmetic = run_check("arithmetic", lambda: arithmetic_findings(evidence, rules=rules), [])
    for a in arithmetic:
        if a.status == "FAIL":
            findings.append(Finding("UNSUPPORTED_CALC", a.name, a.period, "HIGH",
                "Arithmetic identity failed", {"formula": a.formula, "left": str(a.left),
                "right": str(a.right), "unit": a.unit, "basis": a.basis}))
    for e in evidence:
        findings.extend(run_check("plausibility", lambda: check_plausibility(
            e, catalogue.fields.get(e.field_key), peers=evidence, rules=rules), []))
    findings.extend(run_check("relations", lambda: check_relations(evidence), []))
    stale = run_check("staleness", lambda: stale_findings(evidence, documents, now), [])
    findings.extend(stale)
    findings.extend(run_check("metric_definitions", lambda: metric_definition_findings(metrics, rules=rules), []))
    periods = run_check("period_consistency", lambda: period_flags(evidence), [])
    findings.extend(check_errors)
    # One exception per type/field/period, retaining all contributing evidence.
    merged = {}
    for f in findings:
        key = (f.type, f.field_key, f.period)
        if key in merged:
            from dataclasses import replace
            old = merged[key]
            sources = tuple(dict.fromkeys((*old.sources, *f.sources)))
            merged[key] = replace(old, sources=sources,
                details={"checks": [*old.details.get("checks", [old.details]), f.details]})
        else:
            merged[key] = f
    ordered = sorted(merged.values(), key=lambda f: ({"HIGH": 0, "MEDIUM": 1, "LOW": 2}[f.tier],
                                                      f.type, f.field_key, f.period))
    run_id = str(uuid4())
    exceptions = ExceptionWriter(session)
    for f in ordered:
        exceptions.upsert(case_id=case_id, type=f.type, field_key=f.field_key,
            period_label=f.period, message=f.message, materiality=f.tier,
            details={**f.details, "validation_run_id": run_id},
            source_refs=[_source_ref(e) for e in f.sources])
    blocked = {e.field_id for f in ordered for e in f.sources}
    blocked_groups = {(a.period, a.basis) for a in arithmetic if a.status == "FAIL"}
    blocked_keys = {(f.field_key, f.period) for f in ordered}
    verified = []
    lineage = {}
    fields = FieldRepository(session, catalogue)
    for e in evidence:
        if check_errors or (not e.field_id or e.field_id in blocked or (e.field_key, e.period) in blocked_keys
            or (e.period, e.basis) in blocked_groups or e.status != "extracted_unverified"
            or e.confidence < Decimal("0.90") or not e.document_id or not e.page or not e.excerpt):
            continue
        row = session.get(ExtractedFieldModel, e.field_id)
        if row is None:
            continue
        # Evidence is immutable. Append a verified copy, retaining the original ID in the audit.
        copy = fields.add_field(case_id=case_id, field_key=e.field_key, unit=e.unit,
            period_label=e.period, basis=e.basis, value_numeric=row.value_numeric,
            value_text=row.value_text, document_id=e.document_id, page_no=e.page,
            excerpt=e.excerpt, route="VALIDATION", confidence=e.confidence,
            validation_status="verified", run_id=run_id)
        verified.append(copy.id)
        lineage[copy.id] = e.field_id
    stale_ids = {e.field_id for f in stale for e in f.sources if e.field_id}
    if stale_ids:
        for row in session.scalars(select(ExtractedFieldModel).where(
                ExtractedFieldModel.case_id == case_id, ExtractedFieldModel.route == "VALIDATION")):
            if any((row.field_key, row.period_label, row.basis, row.document_id) ==
                   (e.field_key, e.period, e.basis, e.document_id)
                   for f in stale for e in f.sources):
                stale_ids.add(row.id)
    stale_metrics = []
    for metric in metrics:
        if any(i.get("field_id") in stale_ids for i in (metric.inputs_json or [])):
            metric.metadata_json = {**(metric.metadata_json or {}), "stale": True,
                                    "stale_source_ids": sorted(stale_ids)}
            stale_metrics.append(metric.id)
    from app.modules.validation.reference import detect_reference_defects, reconcile_with_validated_working
    reference_defects = detect_reference_defects(case_id, session=session)
    reconciliations = reconcile_with_validated_working(case_id, session=session, run_id=run_id,
        validated_document_ids=validated_document_ids)
    counts = dict(Counter(f.type for f in ordered))
    if reference_defects:
        counts["SOURCE_QUALITY"] = counts.get("SOURCE_QUALITY", 0) + len(reference_defects)
    from app.modules.exception_report.service import auto_close_if_cleared
    closed = auto_close_if_cleared(case_id, session=session, now=now)
    AuditRepository(session).append(case_id=case_id, actor="validation", action="VALIDATION_COMPLETED",
        entity="validation_run", entity_id=run_id,
        after={"counts": counts, "verified_field_ids": verified, "verified_lineage": lineage,
               "stale_metric_ids": stale_metrics, "auto_closed_ids": [e.id for e in closed],
               "reference_defect_count": len(reference_defects),
               "reconciliation_statuses": dict(Counter(r.status for r in reconciliations)),
               "period_flags": [{"field_key": p.field_key, "periods": list(p.periods), "flag": p.flag}
                                for p in periods]})
    return ValidationReport(run_id, counts, tuple(ordered), tuple(periods),
                            tuple(arithmetic), tuple(verified), tuple(stale_metrics),
                            tuple(reference_defects), tuple(reconciliations))
