
"""
Shared data models for the UC2 calculation engine.

All financial values use Decimal.
No floating-point arithmetic is permitted.

Models preserve:
- Formula definitions
- Resolved input lineage
- Evaluation results
- Calculation statuses
- Calculated metrics
- Recalculation differences
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from types import MappingProxyType
from typing import Any, Mapping

from app.core.periods import Period
from app.core.units import SUPPORTED_UNITS


class CalculationReason:
    DIV_ZERO = "DIV_ZERO"
    NEG_DENOM = "NEG_DENOM"
    NON_COMPARABLE_PERIOD = "NON_COMPARABLE_PERIOD"
    MISSING_INPUT = "MISSING_INPUT"
    BLOCKED_INPUT = "BLOCKED_INPUT"
    NOT_MEANINGFUL = "NOT_MEANINGFUL"
    INTERIM_NOT_ANNUALISED = "INTERIM_NOT_ANNUALISED"


CALCULATED_STATUSES = {"CALCULATED", "CALCULATED_LOW_CONFIDENCE"}
BLOCKED_STATUSES = {"BLOCKED"}
ALLOWED_METRIC_STATUSES = (
    CALCULATED_STATUSES | BLOCKED_STATUSES
)


def _require_non_empty_string(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")


def _require_decimal(value, name):
    if not isinstance(value, Decimal):
        raise TypeError(f"{name} must be Decimal")

    if not value.is_finite():
        raise ValueError(f"{name} must be finite")


def _require_positive_page(value):
    if value is not None:
        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or value <= 0
        ):
            raise ValueError(
                "source_page must be a positive integer"
            )


@dataclass(frozen=True)
class FormulaInput:
    input_name: str
    field_key: str
    period_offset: int = 0
    expected_unit: str | None = None

    def __post_init__(self):
        _require_non_empty_string(
            self.input_name, "input_name"
        )
        _require_non_empty_string(
            self.field_key, "field_key"
        )

        if (
            isinstance(self.period_offset, bool)
            or not isinstance(self.period_offset, int)
        ):
            raise TypeError(
                "period_offset must be an integer"
            )

        if self.expected_unit is not None:
            _require_non_empty_string(
                self.expected_unit, "expected_unit"
            )
            if self.expected_unit not in SUPPORTED_UNITS:
                raise ValueError(
                    f"Unsupported expected_unit: {self.expected_unit!r}"
                )


@dataclass(frozen=True)
class FormulaDefinition:
    formula_id: str
    expression: str
    inputs: tuple[FormulaInput, ...]
    result_unit: str
    display_places: int

    comparable_required: bool = False
    positive_denominator: bool = False
    negative_denominator_not_meaningful: bool = False
    source_note: str = ""
    dependencies: tuple[str, ...] = ()
    formula_name: str = ""

    def __post_init__(self):

        _require_non_empty_string(
            self.formula_id, "formula_id"
        )
        _require_non_empty_string(
            self.expression, "expression"
        )
        _require_non_empty_string(
            self.result_unit, "result_unit"
        )

        if self.result_unit not in SUPPORTED_UNITS:
            raise ValueError(
                f"Unsupported result unit: {self.result_unit}"
            )

        if not isinstance(self.inputs, tuple):
            raise TypeError(
                "inputs must be a tuple"
            )

        if not all(
            isinstance(item, FormulaInput)
            for item in self.inputs
        ):
            raise TypeError(
                "inputs must contain FormulaInput instances"
            )

        if (
            isinstance(self.display_places, bool)
            or not isinstance(self.display_places, int)
            or self.display_places < 0
        ):
            raise ValueError(
                "display_places must be a non-negative integer"
            )

        for name in (
            "comparable_required",
            "positive_denominator",
            "negative_denominator_not_meaningful",
        ):
            if not isinstance(getattr(self, name), bool):
                raise TypeError(
                    f"{name} must be boolean"
                )

        for name in ("source_note", "formula_name"):
            value = getattr(self, name)
            if not isinstance(value, str):
                raise TypeError(f"{name} must be a string")

        if not isinstance(self.dependencies, tuple):
            raise TypeError(
                "dependencies must be a tuple"
            )

        for dependency in self.dependencies:
            _require_non_empty_string(
                dependency, "dependency"
            )

        if len(self.dependencies) != len(set(self.dependencies)):
            raise ValueError(
                "Duplicate formula dependencies"
            )

        input_names = [
            item.input_name for item in self.inputs
        ]

        if len(input_names) != len(set(input_names)):
            raise ValueError(
                "Duplicate formula input names"
            )


@dataclass(frozen=True)
class ResolvedInput:
    input_name: str
    field_key: str
    value: Decimal
    unit: str
    period: Period
    field_id: str

    source_file_id: str | None = None
    source_page: int | None = None
    validation_status: str = "verified"
    override_id: str | None = None
    original_value: Decimal | None = None
    original_unit: str | None = None

    def __post_init__(self):

        for name in (
            "input_name",
            "field_key",
            "unit",
            "field_id",
            "validation_status",
        ):
            _require_non_empty_string(
                getattr(self, name), name
            )

        _require_decimal(self.value, "Resolved input value")

        if self.original_value is None:
            object.__setattr__(self, "original_value", self.value)
        else:
            _require_decimal(self.original_value, "Original resolved input value")

        if self.original_unit is None:
            object.__setattr__(self, "original_unit", self.unit)
        else:
            _require_non_empty_string(self.original_unit, "original_unit")

        if not isinstance(self.period, Period):
            raise TypeError(
                "period must be a Period instance"
            )

        _require_positive_page(self.source_page)

        for name in ("source_file_id", "override_id"):
            value = getattr(self, name)
            if value is not None:
                _require_non_empty_string(value, name)


@dataclass(frozen=True)
class ExceptionStatus:
    reason_code: str
    field_key: str | None = None
    message: str = ""
    status: str = "BLOCKED"

    def __post_init__(self):
        _require_non_empty_string(
            self.reason_code, "reason_code"
        )

        if self.field_key is not None:
            _require_non_empty_string(
                self.field_key, "field_key"
            )

        if not isinstance(self.message, str):
            raise TypeError(
                "message must be a string"
            )

        if self.status not in ALLOWED_METRIC_STATUSES:
            raise ValueError(
                f"Invalid exception status: {self.status}"
            )


@dataclass(frozen=True)
class EvalResult:
    value: Decimal | None
    reason_code: str | None = None

    def __post_init__(self):

        if self.value is not None:
            _require_decimal(
                self.value, "Evaluation result"
            )

        if self.reason_code is not None:
            _require_non_empty_string(
                self.reason_code, "reason_code"
            )

        if self.value is not None and self.reason_code is not None:
            raise ValueError(
                "Successful evaluation cannot have a reason_code"
            )


@dataclass(frozen=True)
class CalculatedMetric:
    metric_id: str
    case_id: str
    formula_id: str
    period: Period

    result: Decimal | None
    display_result: Decimal | None

    formula_text: str
    inputs: tuple[ResolvedInput, ...]

    unit: str
    status: str
    reason_code: str | None

    catalogue_version: str

    computed_at: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    metadata: Mapping[str, Any] = field(
        default_factory=lambda: MappingProxyType({})
    )

    def __post_init__(self):

        object.__setattr__(
            self,
            "metadata",
            MappingProxyType(dict(self.metadata)),
        )

        for name in (
            "metric_id",
            "case_id",
            "formula_id",
            "formula_text",
            "unit",
            "status",
            "catalogue_version",
        ):
            _require_non_empty_string(
                getattr(self, name), name
            )

        for name in ("result", "display_result"):
            value = getattr(self, name)
            if value is not None:
                _require_decimal(value, name)

        if not isinstance(self.period, Period):
            raise TypeError("period must be Period")

        if not isinstance(self.inputs, tuple):
            raise TypeError("inputs must be a tuple")

        if not all(
            isinstance(item, ResolvedInput)
            for item in self.inputs
        ):
            raise TypeError(
                "inputs must contain ResolvedInput instances"
            )

        if self.status not in ALLOWED_METRIC_STATUSES:
            raise ValueError(
                f"Invalid metric status: {self.status}"
            )

        if self.status in CALCULATED_STATUSES:
            if self.result is None or self.display_result is None:
                raise ValueError(
                    "Calculated metric requires both results"
                )
            if self.reason_code is not None:
                raise ValueError(
                    "Calculated metric cannot have a reason code"
                )

        if self.status == "BLOCKED":
            if self.result is not None or self.display_result is not None:
                raise ValueError(
                    "Blocked metric cannot contain results"
                )
            if self.reason_code is None:
                raise ValueError(
                    "Blocked metric requires a reason code"
                )

        if not isinstance(self.computed_at, datetime):
            raise TypeError(
                "computed_at must be datetime"
            )

        if (
            self.computed_at.tzinfo is None
            or self.computed_at.utcoffset() is None
        ):
            raise ValueError(
                "computed_at must be timezone-aware"
            )

        if self.reason_code is not None:
            _require_non_empty_string(
                self.reason_code, "reason_code"
            )


@dataclass(frozen=True)
class MetricDelta:
    metric_id: str
    formula_id: str

    before: Decimal | None
    after: Decimal | None

    changed_field_key: str

    def __post_init__(self):

        for name in (
            "metric_id",
            "formula_id",
            "changed_field_key",
        ):
            _require_non_empty_string(
                getattr(self, name), name
            )

        for name in ("before", "after"):
            value = getattr(self, name)
            if value is not None:
                _require_decimal(value, name)


@dataclass(frozen=True)
class PeerEntry:
    """Single industry peer entry for R-9 list-based peer median P/E."""

    name: str
    pe: Decimal | None
    period: Period | str
    include: bool = True
    rationale: str = ""

    def __post_init__(self) -> None:
        _require_non_empty_string(self.name, "peer name")
        if self.pe is not None:
            _require_decimal(self.pe, "peer pe")
        if not isinstance(self.include, bool):
            raise TypeError("include must be a boolean")
        if not isinstance(self.rationale, str):
            raise TypeError("rationale must be a string")


@dataclass(frozen=True)
class PeerMedianResult:
    """Result of list-based peer median calculation (R-9)."""

    metric: CalculatedMetric
    included_peers: tuple[PeerEntry, ...]
    excluded_peers: tuple[PeerEntry, ...]


@dataclass(frozen=True)
class MarketCapBand:
    """Post-offer market capitalisation at floor and cap issue prices (R-12)."""

    floor: CalculatedMetric
    cap: CalculatedMetric
    floor_price: Decimal
    cap_price: Decimal
    unit: str = "INR crore"
