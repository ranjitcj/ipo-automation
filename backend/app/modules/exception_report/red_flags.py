"""Rule-driven review prompts using cited, verified financial inputs."""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

import yaml
from sqlalchemy import select

from app.db.models.audit import AuditEventModel
from app.db.models.field import ExtractedFieldModel
from app.db.models.metric import CalculatedMetricModel
from app.db.models.exception import ExceptionModel

D = Decimal
RULES_PATH = Path(__file__).resolve().parents[2] / "config_data" / "red_flag_rules.yaml"


@dataclass(frozen=True)
class Signal:
    value: Decimal
    unit: str
    period: str
    sources: tuple[dict, ...]


@dataclass(frozen=True)
class RedFlag:
    rule_id: str
    status: str
    title: str
    description: str
    value: Decimal | None
    unit: str | None
    period: str
    source_refs: tuple[dict, ...] = ()


def load_rules():
    with RULES_PATH.open(encoding="utf-8") as f:
        return yaml.safe_load(f)["rules"]


def _cited(ref):
    return bool(ref.get("document_id") or ref.get("source_file_id")) and bool(
        ref.get("page") or ref.get("source_page") or ref.get("location"))


def load_signals(session, case_id):
    # Validation copies supersede raw extraction evidence. Never use raw or uncited values.
    last_validation = session.scalars(select(AuditEventModel).where(
        AuditEventModel.case_id == case_id, AuditEventModel.action == "VALIDATION_COMPLETED")
        .order_by(AuditEventModel.seq.desc())).first()
    rows = list(session.scalars(select(ExtractedFieldModel).where(
        ExtractedFieldModel.case_id == case_id, ExtractedFieldModel.route == "VALIDATION",
        ExtractedFieldModel.superseded.is_(False)).order_by(
        ExtractedFieldModel.created_at, ExtractedFieldModel.id)))
    latest = {}
    for r in rows:
        if last_validation and r.run_id != last_validation.entity_id:
            continue
        latest[(r.field_key, r.period_label, r.basis)] = r
    candidates = {}
    for (key, period, basis), r in latest.items():
        if r.validation_status not in {"verified", "overridden"} or r.value_numeric is None:
            continue
        ref = {"document_id": r.document_id, "page": r.page_no, "excerpt": r.excerpt, "field_id": r.id}
        if _cited(ref):
            candidates.setdefault((key, period), []).append(Signal(r.value_numeric, r.unit, period, (ref,)))
    signals = {}
    for key, vals in candidates.items():
        if len({(v.value, v.unit) for v in vals}) == 1:
            signals[key] = Signal(vals[0].value, vals[0].unit, key[1],
                                  tuple(s for v in vals for s in v.sources))
    metrics = session.scalars(select(CalculatedMetricModel).where(
        CalculatedMetricModel.case_id == case_id)
        .order_by(CalculatedMetricModel.version, CalculatedMetricModel.computed_at))
    latest_metrics = {}
    for m in metrics:
        latest_metrics[(m.formula_id, m.period_label)] = m
    for m in latest_metrics.values():
        stale = (m.metadata_json or {}).get("stale", False)
        if m.status != "CALCULATED" or m.result is None or str(stale).lower() == "true":
            continue
        inputs = m.inputs_json or []
        if not inputs or not all(isinstance(i, dict) and i.get("validation_status") in
                                 {"verified", "overridden"} and _cited(i) for i in inputs):
            continue
        signals[(m.formula_id, m.period_label)] = Signal(m.result, m.unit, m.period_label, tuple(inputs))
    return signals


def _annual(period):
    import re
    return bool(re.fullmatch(r"FY\d{2,4}", period, re.I))


def evaluate_rules(signals, rules, *, quality_notes=()):
    periods = sorted({period for _, period in signals})
    flags = []
    for rule in rules:
        kind, keys = rule["kind"], rule["inputs"]
        title, rid = rule["title"], rule["id"]
        if kind == "source_quality":
            for note in quality_notes:
                refs = tuple(r for r in note.get("source_refs", ()) if _cited(r))
                if refs:
                    flags.append(RedFlag(rid, "FLAGGED", title, "Review source quality observations.",
                        None, None, note.get("period", "N/A"), refs))
            if not quality_notes:
                flags.append(RedFlag(rid, "NOT_EVALUATED", title, "Missing cited source-quality observations.",
                                     None, None, "N/A"))
            continue
        selected = periods or ["N/A"]
        for period in selected:
            if kind == "trend" and not _annual(period):
                flags.append(RedFlag(rid, "NOT_EVALUATED", title,
                    "Interim period is non-comparable with annual periods.", None, None, period))
                continue
            vals = [signals.get((k, period)) for k in keys]
            missing = [k for k, v in zip(keys, vals) if v is None]
            if missing:
                flags.append(RedFlag(rid, "NOT_EVALUATED", title, "Missing input: " + ", ".join(missing),
                                     None, None, period))
                continue
            refs = tuple(r for v in vals for r in v.sources)
            value, unit, flagged = vals[0].value, vals[0].unit, False
            if kind == "negative_ocf":
                flagged = value < 0 and vals[1].value > 0
            elif kind == "margin_points":
                if vals[1].value == 0 or vals[0].unit != vals[1].unit:
                    flags.append(RedFlag(rid, "NOT_EVALUATED", title,
                        "Missing comparable revenue denominator.", None, None, period, refs))
                    continue
                value, unit = value / vals[1].value * 100, "percentage points"
                flagged = value >= D(str(rule["minimum"]))
            elif kind == "trend":
                prior = [p for p in periods if _annual(p) and p < period and (keys[0], p) in signals]
                if not prior:
                    flags.append(RedFlag(rid, "NOT_EVALUATED", title,
                        "Missing prior annual " + keys[0], None, None, period, refs))
                    continue
                prev = signals[(keys[0], max(prior))]
                if prev.unit != unit:
                    flags.append(RedFlag(rid, "NOT_EVALUATED", title,
                        "Missing comparable prior unit.", None, None, period, refs))
                    continue
                value = value - prev.value
                refs += prev.sources
                flagged = abs(value) >= D(str(rule["minimum"]))
            elif kind == "positive":
                flagged = value > 0
            elif kind == "customer_share":
                flagged = value >= D(str(rule["minimum"]))
            else:
                raise ValueError("Unknown red flag rule kind: " + kind)
            description = "Review prompt for " + title.lower() + "." if flagged else "Rule threshold not met."
            if kind == "margin_points":
                description += f" Write-back amount: {vals[0].value} {vals[0].unit}."
            flags.append(RedFlag(rid, "FLAGGED" if flagged else "CLEAR", title, description,
                                 value, unit, period, refs))
    return flags


def evaluate_red_flags(case_id, *, session):
    notes = [{"period": e.period_label, "source_refs": e.source_refs_json}
             for e in session.scalars(select(ExceptionModel).where(
                 ExceptionModel.case_id == case_id, ExceptionModel.type == "SOURCE_QUALITY",
                 ExceptionModel.status == "OPEN"))]
    return evaluate_rules(load_signals(session, case_id), load_rules(), quality_notes=notes)
