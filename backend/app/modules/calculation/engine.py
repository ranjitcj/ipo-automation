
"""
Calculation engine orchestrator for UC2 IPO automation.

Responsibilities:
- Retrieve formulas from the validated catalogue.
- Resolve declared inputs from the field repository.
- Evaluate expressions using safe Decimal arithmetic.
- Apply display rounding.
- Generate traceable CalculatedMetric objects.
- Preserve calculation statuses and reason codes.

The engine performs no repository persistence.
"""

import ast
from collections import deque
from collections.abc import Mapping, Sequence
from typing import Protocol, runtime_checkable

from app.core.exceptions import UnknownFormulaError
from app.core.periods import Period, PeriodKind, periods_comparable

from decimal import (
    Decimal,
    DivisionByZero,
    InvalidOperation,
    ROUND_HALF_UP,
    localcontext,
)

from uuid import uuid4

from app.modules.calculation.catalogue import (
    CatalogueError,
    FormulaCatalogue,
)

from app.modules.calculation.evaluator import evaluate_formula

from app.modules.calculation.models import (
    CALCULATED_STATUSES,
    CalculatedMetric,
    CalculationReason,
    ExceptionStatus,
    FormulaDefinition,
    MetricDelta,
    ResolvedInput,
)

from app.modules.calculation.resolver import (
    EffectiveFieldValue,
    FieldReader,
    resolve_inputs,
)


@runtime_checkable
class MetricRepository(Protocol):
    """Repository interface for persisting calculated metrics and run versions."""

    def save(self, metric: CalculatedMetric) -> None:
        """Persist a single CalculatedMetric record."""
        ...

    def save_run(
        self,
        case_id: str,
        metrics: Sequence[CalculatedMetric],
    ) -> int:
        """Persist an immutable calculation run version and return version number."""
        ...


class InMemoryMetricRepository:
    """Thread-safe / immutable in-memory MetricRepository for unit/integration tests."""

    def __init__(self) -> None:
        self._singles: list[CalculatedMetric] = []
        self._runs: dict[str, list[tuple[CalculatedMetric, ...]]] = {}

    def save(self, metric: CalculatedMetric) -> None:
        if not isinstance(metric, CalculatedMetric):
            raise TypeError("metric must be CalculatedMetric")
        self._singles.append(metric)

    def save_run(
        self,
        case_id: str,
        metrics: Sequence[CalculatedMetric],
    ) -> int:
        if not isinstance(case_id, str) or not case_id.strip():
            raise ValueError("case_id cannot be empty")
        snapshot = tuple(metrics)
        runs = self._runs.setdefault(case_id, [])
        runs.append(snapshot)
        return len(runs)

    @property
    def saved_metrics(self) -> tuple[CalculatedMetric, ...]:
        return tuple(self._singles)

    def get_runs(self, case_id: str) -> tuple[tuple[CalculatedMetric, ...], ...]:
        return tuple(self._runs.get(case_id, ()))


def calculate_metric(
    catalogue: FormulaCatalogue,
    formula_id: str,
    case_id: str,
    period: Period,
    field_reader: FieldReader,
    metric_repository: MetricRepository | None = None,
) -> CalculatedMetric:
    """
    Execute one formula and return a traceable metric.

    Controlled calculation failures return CalculatedMetric
    objects with appropriate statuses and reason codes.

    Invalid configuration and repository contracts raise errors.
    """

    # -----------------------------------------------------
    # Validate execution arguments
    # -----------------------------------------------------

    if not isinstance(catalogue, FormulaCatalogue):
        raise TypeError(
            "catalogue must be a FormulaCatalogue"
        )

    if not isinstance(formula_id, str) or not formula_id.strip():
        raise ValueError(
            "formula_id cannot be empty"
        )

    if not isinstance(case_id, str) or not case_id.strip():
        raise ValueError(
            "case_id cannot be empty"
        )

    if not isinstance(period, Period):
        raise TypeError(
            "period must be a Period instance"
        )

    if not isinstance(field_reader, FieldReader):
        raise TypeError(
            "field_reader does not implement FieldReader"
        )

    if metric_repository is not None and not isinstance(
        metric_repository, MetricRepository
    ):
        raise TypeError(
            "metric_repository does not implement MetricRepository"
        )

    def _finalize(metric: CalculatedMetric) -> CalculatedMetric:
        if metric_repository is not None:
            metric_repository.save(metric)
        return metric

    # -----------------------------------------------------
    # Retrieve formula
    # -----------------------------------------------------

    formula = catalogue.formulas.get(formula_id)

    if formula is None:
        raise UnknownFormulaError(
            f"Unknown formula_id: {formula_id!r}"
        )

    metric_id = str(uuid4())

    # -----------------------------------------------------
    # Resolve inputs
    # -----------------------------------------------------

    resolved = resolve_inputs(
        formula=formula,
        case_id=case_id,
        period=period,
        field_reader=field_reader,
    )

    # -----------------------------------------------------
    # Handle missing or blocked inputs
    # -----------------------------------------------------

    if isinstance(resolved, ExceptionStatus):

        return _finalize(CalculatedMetric(
            metric_id=metric_id,
            case_id=case_id,
            formula_id=formula.formula_id,
            period=period,
            result=None,
            display_result=None,
            formula_text=formula.expression,
            inputs=(),
            unit=formula.result_unit,
            status=resolved.status,
            reason_code=resolved.reason_code,
            catalogue_version=catalogue.version,
        ))


    # -----------------------------------------------------
    # Validate comparable periods
    # -----------------------------------------------------

    if formula.comparable_required:

        reason = _validate_comparable_periods(
            formula,
            period,
            resolved,
        )

        if reason is not None:
            return _finalize(CalculatedMetric(
                metric_id=metric_id,
                case_id=case_id,
                formula_id=formula.formula_id,
                period=period,
                result=None,
                display_result=None,
                formula_text=formula.expression,
                inputs=tuple(resolved),
                unit=formula.result_unit,
                status="BLOCKED",
                reason_code=reason,
                catalogue_version=catalogue.version,
            ))

    # -----------------------------------------------------
    # Validate positive denominators
    # -----------------------------------------------------

    if formula.positive_denominator:

        reason = _validate_positive_denominators(
            formula,
            resolved,
        )

        if reason is not None:
            return _finalize(CalculatedMetric(
                metric_id=metric_id,
                case_id=case_id,
                formula_id=formula.formula_id,
                period=period,
                result=None,
                display_result=None,
                formula_text=formula.expression,
                inputs=tuple(resolved),
                unit=formula.result_unit,
                status="BLOCKED",
                reason_code=reason,
                catalogue_version=catalogue.version,
            ))

    # -----------------------------------------------------
    # Evaluate formula
    # -----------------------------------------------------

    evaluation = evaluate_formula(
        formula=formula,
        inputs=resolved,
    )

    if evaluation.value is None:

        return _finalize(CalculatedMetric(
            metric_id=metric_id,
            case_id=case_id,
            formula_id=formula.formula_id,
            period=period,
            result=None,
            display_result=None,
            formula_text=formula.expression,
            inputs=tuple(resolved),
            unit=formula.result_unit,
            status="BLOCKED",
            reason_code=(
                evaluation.reason_code
                or CalculationReason.NOT_MEANINGFUL
            ),
            catalogue_version=catalogue.version,
        ))

    # -----------------------------------------------------
    # Apply display rounding
    # -----------------------------------------------------

    quantum = Decimal(1).scaleb(
        -formula.display_places
    )

    try:
        with localcontext() as context:

            # Allow sufficient precision for large values
            # and the requested display decimal places.
            context.prec = max(
                28,
                len(evaluation.value.as_tuple().digits)
                + formula.display_places
                + 2,
                evaluation.value.adjusted()
                + formula.display_places
                + 2,
            )

            display_result = evaluation.value.quantize(
                quantum,
                rounding=ROUND_HALF_UP,
            )

    except InvalidOperation:

        return _finalize(CalculatedMetric(
            metric_id=metric_id,
            case_id=case_id,
            formula_id=formula.formula_id,
            period=period,
            result=None,
            display_result=None,
            formula_text=formula.expression,
            inputs=tuple(resolved),
            unit=formula.result_unit,
            status="BLOCKED",
            reason_code=CalculationReason.NOT_MEANINGFUL,
            catalogue_version=catalogue.version,
        ))

    # -----------------------------------------------------
    # Return calculated metric
    # -----------------------------------------------------

    has_low_confidence = any(
        item.validation_status == "low_confidence"
        for item in resolved
    )
    metric_status = (
        "CALCULATED_LOW_CONFIDENCE"
        if has_low_confidence
        else "CALCULATED"
    )

    return _finalize(CalculatedMetric(
        metric_id=metric_id,
        case_id=case_id,
        formula_id=formula.formula_id,
        period=period,
        result=evaluation.value,
        display_result=display_result,
        formula_text=formula.expression,
        inputs=tuple(resolved),
        unit=formula.result_unit,
        status=metric_status,
        reason_code=None,
        catalogue_version=catalogue.version,
    ))


compute_metric = calculate_metric


# =========================================================
# Calculation policy helpers
# =========================================================

def _evaluate_policy_expression(node, variables):
    """
    Safely evaluate a denominator AST expression using Decimal.

    Supports the same arithmetic operations and approved
    functions as the calculation evaluator.
    """

    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, int):
            raise ValueError("Invalid denominator constant")
        return Decimal(node.value)

    if isinstance(node, ast.Name):
        if node.id not in variables:
            raise ValueError(
                f"Unknown denominator variable: {node.id}"
            )
        return variables[node.id]

    if isinstance(node, ast.BinOp):
        left = _evaluate_policy_expression(node.left, variables)
        right = _evaluate_policy_expression(node.right, variables)

        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
        if isinstance(node.op, ast.Pow):
            return left ** right

        raise ValueError("Unsupported denominator operator")

    if isinstance(node, ast.UnaryOp):
        value = _evaluate_policy_expression(node.operand, variables)

        if isinstance(node.op, ast.USub):
            return -value
        if isinstance(node.op, ast.UAdd):
            return value

        raise ValueError("Unsupported denominator unary operator")

    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.keywords:
            raise ValueError("Unsupported denominator function")

        arguments = [
            _evaluate_policy_expression(arg, variables)
            for arg in node.args
        ]

        if node.func.id == "abs" and len(arguments) == 1:
            return abs(arguments[0])
        if node.func.id == "min" and arguments:
            return min(arguments)
        if node.func.id == "max" and arguments:
            return max(arguments)

        raise ValueError("Unsupported denominator function")

    raise ValueError(
        f"Unsupported denominator expression: {type(node).__name__}"
    )


def _validate_positive_denominators(formula, resolved):
    """
    Ensure every denominator in a formula is strictly positive.

    Returns:
        None when valid.
        CalculationReason.DIV_ZERO for zero denominator.
        CalculationReason.NEG_DENOM for negative denominator.
    """

    tree = ast.parse(formula.expression, mode="eval")

    variables = {
        item.input_name: item.value
        for item in resolved
    }

    denominators = []

    for node in ast.walk(tree):
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            denominators.append(node.right)

    if not denominators:
        raise CatalogueError(
            f"Formula {formula.formula_id!r} requires a positive "
            "denominator but contains no division"
        )

    for denominator_node in denominators:
        try:
            denominator = _evaluate_policy_expression(
                denominator_node,
                variables,
            )
        except (
            DivisionByZero,
            ZeroDivisionError,
            InvalidOperation,
        ):
            return CalculationReason.DIV_ZERO

        if denominator == 0:
            return CalculationReason.DIV_ZERO

        if denominator < 0:
            if getattr(formula, "negative_denominator_not_meaningful", False):
                return CalculationReason.NOT_MEANINGFUL
            return CalculationReason.NEG_DENOM

    return None


def _periods_compatible_for_calc(
    target_period: Period,
    input_period: Period,
) -> bool:
    """
    Compare two periods for calculation comparability.

    Point-in-time balance sheet inputs for the same end date are
    comparable with an annual or interim flow period ending that date.
    """

    if periods_comparable(target_period, input_period):
        return True

    if (
        input_period.kind == PeriodKind.POINT_IN_TIME
        and target_period.kind in {PeriodKind.ANNUAL, PeriodKind.INTERIM}
        and input_period.end_date is not None
        and input_period.end_date == target_period.end_date
    ):
        return True

    if (
        target_period.kind == PeriodKind.POINT_IN_TIME
        and input_period.kind in {PeriodKind.ANNUAL, PeriodKind.INTERIM}
        and target_period.end_date is not None
        and target_period.end_date == input_period.end_date
    ):
        return True

    return False


def check_comparability(
    formula: FormulaDefinition,
    inputs: Sequence[ResolvedInput],
) -> str | None:
    """
    Verify pairwise comparability of resolved inputs when
    formula.comparable_required is True.
    """

    if not getattr(formula, "comparable_required", False):
        return None

    if not inputs:
        return CalculationReason.NON_COMPARABLE_PERIOD

    for i, first in enumerate(inputs):
        for second in inputs[i + 1 :]:
            if not _periods_compatible_for_calc(first.period, second.period):
                return CalculationReason.NON_COMPARABLE_PERIOD

    return None


def _validate_comparable_periods(formula, requested_period, resolved):
    """
    Ensure every resolved input period is comparable with
    the requested calculation period and pairwise comparable.
    """

    if not resolved:
        return CalculationReason.NON_COMPARABLE_PERIOD

    for item in resolved:
        if not _periods_compatible_for_calc(
            requested_period,
            item.period,
        ):
            return CalculationReason.NON_COMPARABLE_PERIOD

    for i, first in enumerate(resolved):
        for second in resolved[i + 1 :]:
            if not _periods_compatible_for_calc(first.period, second.period):
                return CalculationReason.NON_COMPARABLE_PERIOD

    return None


# =========================================================
# 3.11 Dependent metric recomputation
# =========================================================

class _ComputedMetricOverlayFieldReader:
    """
    FieldReader adapter that exposes newly recomputed metrics
    to downstream formulas while respecting reviewer overrides.
    """

    def __init__(
        self,
        base_reader: FieldReader,
        catalogue: FormulaCatalogue,
        computed: dict[tuple[str, Period], CalculatedMetric],
    ):
        self._base = base_reader
        self._catalogue = catalogue
        self._computed = computed

    def has_field_key(self, field_key: str) -> bool:
        return (
            self._base.has_field_key(field_key)
            or field_key in self._catalogue.formulas
        )

    def get_effective_value(
        self,
        case_id: str,
        field_key: str,
        period: Period,
        period_offset: int = 0,
    ) -> EffectiveFieldValue | None:
        base_record = self._base.get_effective_value(
            case_id=case_id,
            field_key=field_key,
            period=period,
            period_offset=period_offset,
        )

        # Reviewer overrides always take precedence over recomputed metrics.
        if (
            base_record is not None
            and base_record.validation_status == "overridden"
        ):
            return base_record

        if period_offset == 0:
            metric = self._computed.get((field_key, period))
            if metric is not None:
                if metric.status in CALCULATED_STATUSES:
                    downstream_status = (
                        "low_confidence"
                        if metric.status == "CALCULATED_LOW_CONFIDENCE"
                        else "verified"
                    )
                    return EffectiveFieldValue(
                        field_key=field_key,
                        value=metric.result,
                        unit=metric.unit,
                        period=metric.period,
                        field_id=metric.metric_id,
                        validation_status=downstream_status,
                    )

                validation_status = (
                    "conflict"
                    if metric.reason_code == CalculationReason.BLOCKED_INPUT
                    else "not_available"
                )
                return EffectiveFieldValue(
                    field_key=field_key,
                    value=None,
                    unit=metric.unit,
                    period=metric.period,
                    field_id=metric.metric_id,
                    validation_status=validation_status,
                )

        return base_record


def _build_dependency_graph(
    catalogue: FormulaCatalogue,
) -> tuple[dict[str, set[str]], dict[str, set[str]], dict[str, set[str]]]:
    """
    Build reverse field-to-formula and formula-to-formula dependency maps.

    Returns:
        - field_to_formulas: field_key -> set of formula_ids using it directly.
        - upstream_formulas: formula_id -> set of upstream formula_ids.
        - downstream_formulas: formula_id -> set of downstream formula_ids.
    """

    field_to_formulas: dict[str, set[str]] = {}
    upstream_formulas: dict[str, set[str]] = {
        fid: set() for fid in catalogue.formulas
    }
    downstream_formulas: dict[str, set[str]] = {
        fid: set() for fid in catalogue.formulas
    }

    formula_ids = set(catalogue.formulas)

    for formula_id, formula in catalogue.formulas.items():
        for inp in formula.inputs:
            field_to_formulas.setdefault(inp.field_key, set()).add(
                formula_id
            )
            if inp.field_key in formula_ids and inp.field_key != formula_id:
                upstream_formulas[formula_id].add(inp.field_key)
                downstream_formulas[inp.field_key].add(formula_id)

        for dep in formula.dependencies:
            if dep in formula_ids and dep != formula_id:
                upstream_formulas[formula_id].add(dep)
                downstream_formulas[dep].add(formula_id)

    return field_to_formulas, upstream_formulas, downstream_formulas


def _affected_formulas_toposorted(
    catalogue: FormulaCatalogue,
    changed_field_key: str,
) -> list[str]:
    """
    Find every formula directly or transitively dependent on changed_field_key
    and return them in topological evaluation order.
    """

    field_to_formulas, upstream_formulas, downstream_formulas = (
        _build_dependency_graph(catalogue)
    )

    seeds = set(field_to_formulas.get(changed_field_key, ()))
    if not seeds:
        return []

    affected: set[str] = set()
    queue = deque(sorted(seeds))

    while queue:
        current = queue.popleft()
        if current in affected:
            continue
        affected.add(current)
        for dependent in sorted(downstream_formulas.get(current, ())):
            if dependent not in affected:
                queue.append(dependent)

    # Topological sort on the induced subgraph of affected formulas.
    in_degree = {
        fid: len(upstream_formulas[fid] & affected)
        for fid in affected
    }
    ready = sorted(fid for fid, deg in in_degree.items() if deg == 0)
    ordered: list[str] = []

    while ready:
        current = ready.pop(0)
        ordered.append(current)
        for dependent in sorted(downstream_formulas[current] & affected):
            in_degree[dependent] -= 1
            if in_degree[dependent] == 0:
                ready.append(dependent)
        ready.sort()

    if len(ordered) != len(affected):
        raise CatalogueError(
            "Circular formula dependency detected during recomputation"
        )

    return ordered


def recompute_dependents(
    case_id: str,
    changed_field_key: str,
    catalogue: FormulaCatalogue,
    field_reader: FieldReader,
    existing_metrics: Sequence[CalculatedMetric],
    periods: Sequence[Period] | None = None,
) -> list[MetricDelta]:
    """
    Recompute only metrics that directly or transitively depend on
    changed_field_key and return the list of changed MetricDelta records.

    Args:
        case_id: IPO case identifier.
        changed_field_key: Corrected/overridden field key.
        catalogue: Validated formula catalogue.
        field_reader: Effective field value reader (override-aware).
        existing_metrics: Previously computed metrics for comparison and
            period discovery.
        periods: Optional explicit sequence of periods to recompute.

    Returns:
        List of MetricDelta for metrics whose value, status, or reason
        changed. Returns an empty list if no catalogued metric depends on
        changed_field_key.
    """

    if not isinstance(case_id, str) or not case_id.strip():
        raise ValueError("case_id cannot be empty")

    if not isinstance(changed_field_key, str) or not changed_field_key.strip():
        raise ValueError("changed_field_key cannot be empty")

    if not isinstance(catalogue, FormulaCatalogue):
        raise TypeError("catalogue must be a FormulaCatalogue")

    if not isinstance(field_reader, FieldReader):
        raise TypeError("field_reader does not implement FieldReader")

    if not isinstance(existing_metrics, Sequence):
        raise TypeError("existing_metrics must be a sequence")

    for metric in existing_metrics:
        if not isinstance(metric, CalculatedMetric):
            raise TypeError(
                "existing_metrics must contain CalculatedMetric instances"
            )

    if periods is not None:
        if not isinstance(periods, Sequence):
            raise TypeError("periods must be a sequence")
        for item in periods:
            if not isinstance(item, Period):
                raise TypeError("periods must contain Period instances")

    ordered_formulas = _affected_formulas_toposorted(
        catalogue=catalogue,
        changed_field_key=changed_field_key,
    )

    if not ordered_formulas:
        return []

    # Index latest existing metric per (formula_id, period) for this case.
    latest_by_key: dict[tuple[str, Period], CalculatedMetric] = {}
    periods_by_formula: dict[str, list[Period]] = {}
    all_case_periods: list[Period] = []

    for metric in existing_metrics:
        if metric.case_id != case_id:
            continue

        key = (metric.formula_id, metric.period)
        prev = latest_by_key.get(key)
        if prev is None or metric.computed_at >= prev.computed_at:
            latest_by_key[key] = metric

        formula_periods = periods_by_formula.setdefault(
            metric.formula_id, []
        )
        if metric.period not in formula_periods:
            formula_periods.append(metric.period)

        if metric.period not in all_case_periods:
            all_case_periods.append(metric.period)

    explicit_periods = (
        list(dict.fromkeys(periods)) if periods is not None else None
    )

    newly_computed: dict[tuple[str, Period], CalculatedMetric] = {}
    overlay_reader = _ComputedMetricOverlayFieldReader(
        base_reader=field_reader,
        catalogue=catalogue,
        computed=newly_computed,
    )

    deltas: list[MetricDelta] = []

    for formula_id in ordered_formulas:
        if explicit_periods is not None:
            target_periods = explicit_periods
        else:
            target_periods = periods_by_formula.get(
                formula_id, all_case_periods
            )

        for target_period in target_periods:
            before_metric = latest_by_key.get((formula_id, target_period))

            new_metric = calculate_metric(
                catalogue=catalogue,
                formula_id=formula_id,
                case_id=case_id,
                period=target_period,
                field_reader=overlay_reader,
            )

            newly_computed[(formula_id, target_period)] = new_metric

            before_val = (
                before_metric.result if before_metric is not None else None
            )
            after_val = new_metric.result

            changed = (
                before_metric is None
                or before_val != after_val
                or before_metric.status != new_metric.status
                or before_metric.reason_code != new_metric.reason_code
            )

            if changed:
                deltas.append(
                    MetricDelta(
                        metric_id=new_metric.metric_id,
                        formula_id=formula_id,
                        before=before_val,
                        after=after_val,
                        changed_field_key=changed_field_key,
                    )
                )

    return deltas


# =========================================================
# 3.6 Full-catalogue dependency-ordered execution
# =========================================================


def _toposort_all_formulas(catalogue: FormulaCatalogue) -> list[str]:
    """Return every formula_id in topological evaluation order."""

    _, upstream_formulas, downstream_formulas = _build_dependency_graph(
        catalogue
    )

    in_degree = {
        fid: len(upstream_formulas[fid])
        for fid in catalogue.formulas
    }
    ready = sorted(fid for fid, deg in in_degree.items() if deg == 0)
    ordered: list[str] = []

    while ready:
        current = ready.pop(0)
        ordered.append(current)
        for dependent in sorted(downstream_formulas[current]):
            in_degree[dependent] -= 1
            if in_degree[dependent] == 0:
                ready.append(dependent)
        ready.sort()

    if len(ordered) != len(catalogue.formulas):
        raise CatalogueError(
            "Circular formula dependency detected"
        )

    return ordered


def compute_all(
    case_id: str,
    catalogue: FormulaCatalogue,
    field_reader: FieldReader,
    periods: Sequence[Period] | Mapping[str, Sequence[Period]],
    metric_repository: MetricRepository | None = None,
) -> list[CalculatedMetric]:
    """
    Topologically sort all catalogued formulas and compute every metric
    for every applicable period.

    Metrics whose inputs are missing or blocked still produce a
    CalculatedMetric record with status='BLOCKED' and reason_code.
    Re-running creates a new run version in metric_repository without
    mutating prior runs.
    """

    if not isinstance(case_id, str) or not case_id.strip():
        raise ValueError("case_id cannot be empty")

    if not isinstance(catalogue, FormulaCatalogue):
        raise TypeError("catalogue must be a FormulaCatalogue")

    if not isinstance(field_reader, FieldReader):
        raise TypeError("field_reader does not implement FieldReader")

    if metric_repository is not None and not isinstance(
        metric_repository, MetricRepository
    ):
        raise TypeError(
            "metric_repository does not implement MetricRepository"
        )

    if isinstance(periods, Mapping):
        for fid, period_list in periods.items():
            if not isinstance(fid, str) or not fid.strip():
                raise ValueError("formula_id key in periods must be non-empty")
            if not isinstance(period_list, Sequence):
                raise TypeError("periods mapping values must be sequences")
            for p in period_list:
                if not isinstance(p, Period):
                    raise TypeError("periods must contain Period instances")
    elif isinstance(periods, Sequence):
        if not periods:
            raise ValueError("periods cannot be empty")
        for p in periods:
            if not isinstance(p, Period):
                raise TypeError("periods must contain Period instances")
    else:
        raise TypeError(
            "periods must be a sequence of Period or mapping of formula_id -> periods"
        )

    ordered_formulas = _toposort_all_formulas(catalogue)
    computed: dict[tuple[str, Period], CalculatedMetric] = {}
    overlay_reader = _ComputedMetricOverlayFieldReader(
        base_reader=field_reader,
        catalogue=catalogue,
        computed=computed,
    )

    results: list[CalculatedMetric] = []

    for formula_id in ordered_formulas:
        target_periods = (
            periods.get(formula_id, ())
            if isinstance(periods, Mapping)
            else periods
        )
        for target_period in target_periods:
            metric = calculate_metric(
                catalogue=catalogue,
                formula_id=formula_id,
                case_id=case_id,
                period=target_period,
                field_reader=overlay_reader,
            )
            computed[(formula_id, target_period)] = metric
            results.append(metric)

    if metric_repository is not None:
        metric_repository.save_run(case_id, results)

    return results
