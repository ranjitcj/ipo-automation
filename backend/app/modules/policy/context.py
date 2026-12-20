"""
EvaluationContext builder from repositories/stores (R-8).

Replaces ad-hoc dictionary assembly with build_evaluation_context(case_id, ...)
that reads FieldReader records, stored CalculatedMetric records, reviewer case
inputs, and ExposureSummary without substituting 0 for missing items.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Mapping, Sequence

from app.core.periods import Period
from app.modules.calculation.models import CalculatedMetric
from app.modules.calculation.resolver import EffectiveFieldValue, FieldReader
from app.modules.policy.models import (
    EvaluationContext,
    ExposureSummary,
    ManualConditionResolution,
    PolicyVersion,
    RatingRecord,
)


def _metric_to_dict(metrics: Sequence[CalculatedMetric] | Mapping[str, CalculatedMetric]) -> dict[str, CalculatedMetric]:
    if isinstance(metrics, Mapping):
        return dict(metrics)
    mapped: dict[str, CalculatedMetric] = {}
    for metric in metrics:
        if not isinstance(metric, CalculatedMetric):
            raise TypeError("metrics must contain CalculatedMetric instances")
        prev = mapped.get(metric.formula_id)
        if prev is None or (metric.period.end_date, metric.computed_at) >= (prev.period.end_date, prev.computed_at):
            mapped[metric.formula_id] = metric
    return mapped


def build_evaluation_context(
    case_id: str,
    *,
    regime: str = "MAINBOARD",
    policy_version: PolicyVersion | None = None,
    policy_version_confirmed: bool = False,
    field_reader: FieldReader | None = None,
    field_keys: Sequence[str] = (),
    periods: Sequence[Period] = (),
    default_period: Period | None = None,
    metrics: Sequence[CalculatedMetric] | Mapping[str, CalculatedMetric] = (),
    case_inputs: Mapping[str, Any] | None = None,
    exposure: ExposureSummary | None = None,
    rating: RatingRecord | None = None,
    reference_exposure: Decimal | None = None,
    manual_resolutions: Mapping[str, ManualConditionResolution] | None = None,
    price_band_status: str = "verified",
    price_snapshot_timestamp: datetime | None = None,
    price_snapshot_is_stale: bool = False,
    snapshot_max_age_hours: int = 24,
    flags: Mapping[str, Any] | None = None,
    as_of: datetime | None = None,
    reference_date: date | None = None,
) -> EvaluationContext:
    """
    Assemble an immutable EvaluationContext from store readers and stored records.

    Missing fields or missing/blocked metrics remain absent or carry their
    missing/blocked status; never defaulted to zero.
    """
    if not isinstance(case_id, str) or not case_id.strip():
        raise ValueError("case_id cannot be empty")

    fields_map: dict[str, EffectiveFieldValue] = {}
    field_history: list[EffectiveFieldValue] = []

    lookup_periods = list(periods)
    if default_period is not None and default_period not in lookup_periods:
        lookup_periods.insert(0, default_period)

    if field_reader is not None:
        if not isinstance(field_reader, FieldReader):
            raise TypeError("field_reader does not implement FieldReader")

        for fk in field_keys:
            if not field_reader.has_field_key(fk):
                continue
            for p in lookup_periods:
                rec = field_reader.get_effective_value(
                    case_id=case_id,
                    field_key=fk,
                    period=p,
                    period_offset=0,
                )
                if rec is not None:
                    field_history.append(rec)
                    # Store first valid or latest period record under fk cleanly;
                    # retain period-specific key too so multi-year fields remain inspectable.
                    period_scoped_key = f"{fk}:{p.label}"
                    fields_map[period_scoped_key] = rec
                    if fk not in fields_map or (
                        fields_map[fk].value is None and rec.value is not None
                    ):
                        fields_map[fk] = rec

    metrics_map = _metric_to_dict(metrics)
    reviewer_inputs = dict(case_inputs or {})

    return EvaluationContext(
        case_id=case_id,
        regime=regime,
        policy_version=policy_version,
        policy_version_confirmed=policy_version_confirmed,
        metrics=metrics_map,
        fields=fields_map,
        field_history=tuple(field_history),
        reviewer_inputs=reviewer_inputs,
        rating=rating,
        exposure=exposure,
        reference_exposure=reference_exposure,
        manual_resolutions=dict(manual_resolutions or {}),
        price_band_status=price_band_status,
        price_snapshot_timestamp=price_snapshot_timestamp,
        price_snapshot_is_stale=price_snapshot_is_stale,
        snapshot_max_age_hours=snapshot_max_age_hours,
        flags=dict(flags or {}),
        as_of=as_of,
        reference_date=reference_date,
    )
