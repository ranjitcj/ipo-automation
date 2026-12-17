
"""Reconciliation engine for UC2 IPO automation.

Responsibilities:

Compare previously calculated metrics with recalculated metrics.
Detect added, removed, changed and unchanged metrics.
Identify changed input fields.
Calculate exact Decimal differences.
Detect calculation status transitions.
Preserve calculation lineage.
Identify changes in calculation reasons.
Produce an immutable reconciliation report.

Rules:

Decimal arithmetic only.
Never modify original CalculatedMetric objects.
Never use display-rounded values for difference calculations.
Reconciliation performs no repository persistence.
Metric identity is based on case, formula and reporting period.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Mapping

from app.core.numeric import within_tolerance
from app.modules.calculation.models import (
    CALCULATED_STATUSES,
    CalculatedMetric,
    MetricDelta,
    ResolvedInput,
)


# =========================================================
# Reconciliation statuses
# =========================================================

ADDED = "ADDED"
REMOVED = "REMOVED"
CHANGED = "CHANGED"
UNCHANGED = "UNCHANGED"

CALCULATION_STATUS_CHANGED = "CALCULATION_STATUS_CHANGED"

ALLOWED_RECONCILIATION_STATUSES = {
    ADDED,
    REMOVED,
    CHANGED,
    UNCHANGED,
}


# =========================================================
# Validation helpers
# =========================================================

def _require_non_empty_string(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(
            f"{name} must be a non-empty string"
        )


def _require_decimal(value, name):
    if not isinstance(value, Decimal):
        raise TypeError(
            f"{name} must be Decimal"
        )

    if not value.is_finite():
        raise ValueError(
            f"{name} must be finite"
        )


def _validate_metric(metric):
    if not isinstance(metric, CalculatedMetric):
        raise TypeError(
            "Reconciliation inputs must contain CalculatedMetric instances"
        )


# =========================================================
# Metric identity
# =========================================================

@dataclass(frozen=True)
class MetricIdentity:
    """Stable identity for matching metrics across calculation runs.

    metric_id is intentionally excluded because recalculation
    generates a new metric ID.

    Identity consists of:
    - case_id
    - formula_id
    - reporting period
    """

    case_id: str
    formula_id: str
    period: object

    def __post_init__(self):
        _require_non_empty_string(
            self.case_id, "case_id"
        )

        _require_non_empty_string(
            self.formula_id, "formula_id"
        )

    @classmethod
    def from_metric(cls, metric):
        _validate_metric(metric)

        return cls(
            case_id=metric.case_id,
            formula_id=metric.formula_id,
            period=metric.period,
        )


# =========================================================
# Input-level reconciliation
# =========================================================

@dataclass(frozen=True)
class InputDelta:
    """Difference between an individual resolved formula input.

    before and after preserve the original unrounded Decimal values.
    """

    field_key: str

    before: Decimal | None
    after: Decimal | None

    difference: Decimal | None

    before_period: object | None = None
    after_period: object | None = None

    before_field_id: str | None = None
    after_field_id: str | None = None

    before_override_id: str | None = None
    after_override_id: str | None = None

    def __post_init__(self):

        _require_non_empty_string(
            self.field_key, "field_key"
        )

        for name in (
            "before",
            "after",
            "difference",
        ):
            value = getattr(self, name)

            if value is not None:
                _require_decimal(value, name)


# =========================================================
# Metric reconciliation result
# =========================================================

@dataclass(frozen=True)
class MetricReconciliation:
    """Reconciliation result for one formula and reporting period."""

    identity: MetricIdentity

    status: str

    before_metric_id: str | None
    after_metric_id: str | None

    before_result: Decimal | None
    after_result: Decimal | None

    absolute_difference: Decimal | None

    before_status: str | None
    after_status: str | None

    before_reason_code: str | None
    after_reason_code: str | None

    input_deltas: tuple[InputDelta, ...]

    changed_field_keys: tuple[str, ...]

    def __post_init__(self):

        if self.status not in ALLOWED_RECONCILIATION_STATUSES:
            raise ValueError(
                f"Invalid reconciliation status: {self.status}"
            )

        for name in (
            "before_result",
            "after_result",
            "absolute_difference",
        ):
            value = getattr(self, name)

            if value is not None:
                _require_decimal(value, name)

        if not isinstance(self.input_deltas, tuple):
            raise TypeError(
                "input_deltas must be a tuple"
            )

        if not isinstance(self.changed_field_keys, tuple):
            raise TypeError(
                "changed_field_keys must be a tuple"
            )

        if not all(
            isinstance(item, InputDelta)
            for item in self.input_deltas
        ):
            raise TypeError(
                "input_deltas must contain InputDelta instances"
            )


# =========================================================
# Reconciliation report
# =========================================================

@dataclass(frozen=True)
class ReconciliationReport:
    """Complete reconciliation report for two calculation snapshots."""

    case_id: str

    reconciliations: tuple[MetricReconciliation, ...]

    total_before: int
    total_after: int

    added_count: int
    removed_count: int
    changed_count: int
    unchanged_count: int

    status_changed_count: int

    def __post_init__(self):

        _require_non_empty_string(
            self.case_id, "case_id"
        )

        if not isinstance(self.reconciliations, tuple):
            raise TypeError(
                "reconciliations must be a tuple"
            )

        for name in (
            "total_before",
            "total_after",
            "added_count",
            "removed_count",
            "changed_count",
            "unchanged_count",
            "status_changed_count",
        ):
            value = getattr(self, name)

            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or value < 0
            ):
                raise ValueError(
                    f"{name} must be a non-negative integer"
                )


# =========================================================
# Input comparison
# =========================================================

def _input_identity(item: ResolvedInput):
    """Identify an input by its declared formula input name.

    field_key is included to detect changes in field mapping.
    """

    return (
        item.input_name,
        item.field_key,
    )


def _compare_inputs(
    before_inputs: tuple[ResolvedInput, ...],
    after_inputs: tuple[ResolvedInput, ...],
) -> tuple[InputDelta, ...]:

    before_map = {
        _input_identity(item): item
        for item in before_inputs
    }

    after_map = {
        _input_identity(item): item
        for item in after_inputs
    }

    all_keys = sorted(
        set(before_map) | set(after_map)
    )

    deltas = []

    for key in all_keys:

        before = before_map.get(key)
        after = after_map.get(key)

        before_value = (
            before.value if before is not None else None
        )

        after_value = (
            after.value if after is not None else None
        )

        difference = None

        if before is not None and after is not None:
            difference = after_value - before_value

        changed = (
            before is None
            or after is None
            or before_value != after_value
            or before.unit != after.unit
            or before.period != after.period
            or before.field_id != after.field_id
            or before.source_file_id != after.source_file_id
            or before.source_page != after.source_page
            or before.validation_status != after.validation_status
            or before.override_id != after.override_id
        )

        if not changed:
            continue

        field_key = (
            after.field_key if after is not None
            else before.field_key
        )

        deltas.append(
            InputDelta(
                field_key=field_key,
                before=before_value,
                after=after_value,
                difference=difference,
                before_period=(
                    before.period if before is not None else None
                ),
                after_period=(
                    after.period if after is not None else None
                ),
                before_field_id=(
                    before.field_id if before is not None else None
                ),
                after_field_id=(
                    after.field_id if after is not None else None
                ),
                before_override_id=(
                    before.override_id if before is not None else None
                ),
                after_override_id=(
                    after.override_id if after is not None else None
                ),
            )
        )

    return tuple(deltas)


# =========================================================
# Metric comparison
# =========================================================

def _compare_metric(
    before: CalculatedMetric | None,
    after: CalculatedMetric | None,
    identity: MetricIdentity,
) -> MetricReconciliation:

    if before is None:

        return MetricReconciliation(
            identity=identity,
            status=ADDED,
            before_metric_id=None,
            after_metric_id=after.metric_id,
            before_result=None,
            after_result=after.result,
            absolute_difference=None,
            before_status=None,
            after_status=after.status,
            before_reason_code=None,
            after_reason_code=after.reason_code,
            input_deltas=(),
            changed_field_keys=(),
        )

    if after is None:

        return MetricReconciliation(
            identity=identity,
            status=REMOVED,
            before_metric_id=before.metric_id,
            after_metric_id=None,
            before_result=before.result,
            after_result=None,
            absolute_difference=None,
            before_status=before.status,
            after_status=None,
            before_reason_code=before.reason_code,
            after_reason_code=None,
            input_deltas=(),
            changed_field_keys=(),
        )

    input_deltas = _compare_inputs(
        before.inputs,
        after.inputs,
    )

    changed_field_keys = tuple(
        sorted({
            item.field_key
            for item in input_deltas
        })
    )

    difference = None

    if before.result is not None and after.result is not None:
        difference = after.result - before.result

    metric_changed = any((
        before.result != after.result,
        before.display_result != after.display_result,
        before.status != after.status,
        before.reason_code != after.reason_code,
        before.unit != after.unit,
        before.formula_text != after.formula_text,
        before.catalogue_version != after.catalogue_version,
        bool(input_deltas),
    ))

    status = CHANGED if metric_changed else UNCHANGED

    return MetricReconciliation(
        identity=identity,
        status=status,
        before_metric_id=before.metric_id,
        after_metric_id=after.metric_id,
        before_result=before.result,
        after_result=after.result,
        absolute_difference=difference,
        before_status=before.status,
        after_status=after.status,
        before_reason_code=before.reason_code,
        after_reason_code=after.reason_code,
        input_deltas=input_deltas,
        changed_field_keys=changed_field_keys,
    )


# =========================================================
# Main reconciliation function
# =========================================================

def reconcile_metrics(
    before_metrics: tuple[CalculatedMetric, ...] | list[CalculatedMetric],
    after_metrics: tuple[CalculatedMetric, ...] | list[CalculatedMetric],
    case_id: str,
) -> ReconciliationReport:
    """Reconcile two calculation snapshots for one IPO case.

    Arguments:
        before_metrics:
            Previously calculated metrics.

        after_metrics:
            Newly calculated metrics.

        case_id:
            IPO case identifier.

    Returns:
        ReconciliationReport.

    Raises:
        TypeError:
            Invalid input types.

        ValueError:
            Duplicate metric identities or mixed case IDs.
    """

    _require_non_empty_string(
        case_id, "case_id"
    )

    if not isinstance(before_metrics, (tuple, list)):
        raise TypeError(
            "before_metrics must be a list or tuple"
        )

    if not isinstance(after_metrics, (tuple, list)):
        raise TypeError(
            "after_metrics must be a list or tuple"
        )

    def build_snapshot(metrics, snapshot_name):

        snapshot = {}

        for metric in metrics:

            _validate_metric(metric)

            if metric.case_id != case_id:
                raise ValueError(
                    f"{snapshot_name} contains a metric "
                    f"from another case"
                )

            identity = MetricIdentity.from_metric(metric)

            if identity in snapshot:
                raise ValueError(
                    f"Duplicate metric identity in "
                    f"{snapshot_name}: {identity}"
                )

            snapshot[identity] = metric

        return snapshot

    before_map = build_snapshot(
        before_metrics,
        "before_metrics",
    )

    after_map = build_snapshot(
        after_metrics,
        "after_metrics",
    )

    identities = sorted(
        set(before_map) | set(after_map),
        key=lambda item: (
            item.case_id,
            item.formula_id,
            repr(item.period),
        ),
    )

    reconciliations = tuple(
        _compare_metric(
            before=before_map.get(identity),
            after=after_map.get(identity),
            identity=identity,
        )
        for identity in identities
    )

    added_count = sum(
        item.status == ADDED
        for item in reconciliations
    )

    removed_count = sum(
        item.status == REMOVED
        for item in reconciliations
    )

    changed_count = sum(
        item.status == CHANGED
        for item in reconciliations
    )

    unchanged_count = sum(
        item.status == UNCHANGED
        for item in reconciliations
    )

    status_changed_count = sum(
        item.before_status is not None
        and item.after_status is not None
        and item.before_status != item.after_status
        for item in reconciliations
    )

    return ReconciliationReport(
        case_id=case_id,
        reconciliations=reconciliations,
        total_before=len(before_map),
        total_after=len(after_map),
        added_count=added_count,
        removed_count=removed_count,
        changed_count=changed_count,
        unchanged_count=unchanged_count,
        status_changed_count=status_changed_count,
    )


# =========================================================
# 3.12 Reconcile calculated metric with reported value
# =========================================================

RECON_MATCH = "MATCH"
RECON_MISMATCH = "MISMATCH"
RECON_NOT_COMPARABLE = "NOT_COMPARABLE"
RECON_BLOCKED = "BLOCKED"
DEFAULT_RECON_TOLERANCE = Decimal("0.01")


@dataclass(frozen=True)
class ReconResult:
    """Result of reconciling a calculated metric with an RHP reported value."""

    status: str
    difference: Decimal | None
    note: str | None = None
    exception_type: str | None = None
    metric_id: str | None = None
    formula_id: str | None = None
    calculated_value: Decimal | None = None
    reported_value: Decimal | None = None
    tolerance: Decimal | None = None
    reason_code: str | None = None


ReportedReconciliation = ReconResult


def reconcile_with_reported(
    metric: CalculatedMetric,
    reported_value: Decimal | None,
    tolerance: Decimal = DEFAULT_RECON_TOLERANCE,
) -> ReconResult:
    """
    Compare a calculated metric against a reported RHP value.

    Uses display-rounded figure when available (falling back to unrounded
    result) with exact Decimal tolerance comparison via within_tolerance().

    Status:
        MATCH:
            Difference is within tolerance (note='rounding' when non-zero).

        MISMATCH:
            Difference exceeds tolerance (flags exception_type='CONFLICT'
            for review; never overwrites the printed value).

        NOT_COMPARABLE:
            Reported value is None (missing from RHP).

        BLOCKED:
            Metric was not successfully calculated.
    """

    if not isinstance(metric, CalculatedMetric):
        raise TypeError("metric must be CalculatedMetric")

    if reported_value is not None:
        _require_decimal(reported_value, "reported_value")

    _require_decimal(tolerance, "tolerance")

    if tolerance < Decimal("0"):
        raise ValueError("tolerance cannot be negative")

    if reported_value is None:
        return ReconResult(
            status=RECON_NOT_COMPARABLE,
            difference=None,
            note=None,
            exception_type=None,
            metric_id=metric.metric_id,
            formula_id=metric.formula_id,
            calculated_value=metric.display_result,
            reported_value=None,
            tolerance=tolerance,
            reason_code="MISSING_REPORTED_VALUE",
        )

    if metric.status not in CALCULATED_STATUSES:
        return ReconResult(
            status=RECON_BLOCKED,
            difference=None,
            note=None,
            exception_type=None,
            metric_id=metric.metric_id,
            formula_id=metric.formula_id,
            calculated_value=None,
            reported_value=reported_value,
            tolerance=tolerance,
            reason_code=metric.reason_code or "METRIC_NOT_CALCULATED",
        )

    comparable_value = (
        metric.display_result
        if metric.display_result is not None
        else metric.result
    )

    if comparable_value is None:
        raise ValueError(
            "Calculated metric has no calculation result"
        )

    difference = abs(comparable_value - reported_value)
    is_match = within_tolerance(
        comparable_value,
        reported_value,
        tolerance,
    )

    if is_match:
        note = "rounding" if difference > Decimal("0") else None
        return ReconResult(
            status=RECON_MATCH,
            difference=difference,
            note=note,
            exception_type=None,
            metric_id=metric.metric_id,
            formula_id=metric.formula_id,
            calculated_value=comparable_value,
            reported_value=reported_value,
            tolerance=tolerance,
            reason_code=None,
        )

    return ReconResult(
        status=RECON_MISMATCH,
        difference=difference,
        note=None,
        exception_type="CONFLICT",
        metric_id=metric.metric_id,
        formula_id=metric.formula_id,
        calculated_value=comparable_value,
        reported_value=reported_value,
        tolerance=tolerance,
        reason_code="REPORTED_VALUE_MISMATCH",
    )
