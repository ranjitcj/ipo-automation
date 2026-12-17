"""
Data models for the UC2 Policy Rule Engine (Unit 4).

Rules:
- All monetary, ratio, and percentage values use Decimal.
- Floating-point values are explicitly rejected.
- Statuses map strictly to ComplianceStatus (PASS, FAIL, CONDITIONAL,
  MANUAL_REVIEW, BLOCKED).
"""

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from types import MappingProxyType
from typing import Any, Mapping
from uuid import uuid4

from app.core.clock import utc_now
from app.core.enums import ComplianceStatus
from app.core.units import SUPPORTED_UNITS
from app.modules.calculation.models import CalculatedMetric
from app.modules.calculation.resolver import EffectiveFieldValue


ALLOWED_POLICY_STATUSES = frozenset({"transcribed", "verified", "locked"})
ALLOWED_DEFINITION_STATUSES = frozenset({"confirmed", "pending"})
ALLOWED_REGIMES = frozenset({"MAINBOARD", "SME"})
ALLOWED_OPERATORS = frozenset({">=", "<=", ">", "<", "==", "MANUAL", "CONDITIONAL"})
POLICY_UNITS = frozenset(SUPPORTED_UNITS) | frozenset({"years", "rating", "boolean"})

_MISSING_FIELD_STATUSES = frozenset({"not_available", "not_yet_determined"})
_CONFLICT_FIELD_STATUSES = frozenset({"conflict"})


def _require_non_empty_str(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return value


def _reject_float(value: Any, name: str) -> None:
    if isinstance(value, float):
        raise TypeError(f"{name} must not be a float; use Decimal")


def _require_decimal(value: Any, name: str) -> Decimal:
    _reject_float(value, name)
    if not isinstance(value, Decimal):
        raise TypeError(f"{name} must be a Decimal")
    if not value.is_finite():
        raise ValueError(f"{name} must be finite")
    return value


def _require_positive_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{name} must be a positive integer")
    return value


@dataclass(frozen=True)
class PolicyRule:
    """Single versioned policy rule transcribed from the Investment Policy."""

    rule_id: str
    clause_ref: str
    policy_page: int
    operator: str
    threshold: Decimal | str | None
    unit: str
    required_inputs: tuple[str, ...]
    definition_status: str = "confirmed"
    applies_to: tuple[str, ...] = ("MAINBOARD",)
    rule_name: str = ""
    conditional_outcome: str | None = None
    description: str = ""
    prompt: str = ""
    parameters: Mapping[str, Any] = field(
        default_factory=lambda: MappingProxyType({})
    )

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "parameters",
            MappingProxyType(dict(self.parameters)),
        )
        _require_non_empty_str(self.rule_id, "rule_id")
        _require_non_empty_str(self.clause_ref, "clause_ref")
        _require_positive_int(self.policy_page, "policy_page")

        if self.operator not in ALLOWED_OPERATORS:
            raise ValueError(f"Unsupported policy operator: {self.operator!r}")

        if self.threshold is not None:
            _reject_float(self.threshold, "threshold")
            if isinstance(self.threshold, Decimal):
                _require_decimal(self.threshold, "threshold")
            elif isinstance(self.threshold, str):
                _require_non_empty_str(self.threshold, "threshold")
            else:
                raise TypeError("threshold must be Decimal, str, or None")

        if self.unit not in POLICY_UNITS:
            raise ValueError(f"Unsupported policy unit: {self.unit!r}")

        if not isinstance(self.required_inputs, tuple):
            raise TypeError("required_inputs must be a tuple")
        for item in self.required_inputs:
            _require_non_empty_str(item, "required_input")

        if self.definition_status not in ALLOWED_DEFINITION_STATUSES:
            raise ValueError(
                f"Invalid definition_status: {self.definition_status!r}"
            )

        if not isinstance(self.applies_to, tuple) or not self.applies_to:
            raise ValueError("applies_to must be a non-empty tuple")
        for regime in self.applies_to:
            if regime not in ALLOWED_REGIMES:
                raise ValueError(f"Unsupported regime in applies_to: {regime!r}")

        if self.conditional_outcome is not None:
            ComplianceStatus(self.conditional_outcome)


@dataclass(frozen=True)
class ApprovalRoute:
    """Policy-defined governance and approval routing (never records approval)."""

    regime: str
    status: str
    committee_name: str = ""
    committee_composition: tuple[str, ...] = ()
    recommending_body: str = ""
    approving_authority: str = ""
    fallback_authority: str = ""
    delegated_authority_summary: str = ""
    max_limit_percent_of_net_worth: Decimal | None = None
    clause_ref: str = ""
    policy_page: int | None = None
    workflow_text: str = ""
    reason: str = ""

    def __post_init__(self) -> None:
        _require_non_empty_str(self.regime, "regime")
        if self.status not in {"RESOLVED", "BLOCKED"}:
            raise ValueError(f"Invalid ApprovalRoute status: {self.status!r}")
        if self.max_limit_percent_of_net_worth is not None:
            _require_decimal(
                self.max_limit_percent_of_net_worth,
                "max_limit_percent_of_net_worth",
            )


@dataclass(frozen=True)
class PolicyVersion:
    """Locked or draft versioned Investment Policy configuration."""

    policy_id: str
    bank: str
    version_label: str
    version_date: str
    status: str
    transcribed_by: str
    verified_by: str | None
    source_document_id: str
    content_hash: str
    rating_scale: tuple[str, ...]
    rule_sets: Mapping[str, Mapping[str, PolicyRule]]
    approval_routes: Mapping[str, ApprovalRoute] = field(
        default_factory=lambda: MappingProxyType({})
    )

    def __post_init__(self) -> None:
        _require_non_empty_str(self.policy_id, "policy_id")
        _require_non_empty_str(self.bank, "bank")
        _require_non_empty_str(self.version_label, "version_label")
        _require_non_empty_str(self.version_date, "version_date")
        if self.status not in ALLOWED_POLICY_STATUSES:
            raise ValueError(f"Invalid policy status: {self.status!r}")
        _require_non_empty_str(self.transcribed_by, "transcribed_by")
        _require_non_empty_str(self.source_document_id, "source_document_id")
        _require_non_empty_str(self.content_hash, "content_hash")

        frozen_rule_sets = {
            regime: MappingProxyType(dict(rules))
            for regime, rules in self.rule_sets.items()
        }
        object.__setattr__(
            self,
            "rule_sets",
            MappingProxyType(frozen_rule_sets),
        )
        object.__setattr__(
            self,
            "approval_routes",
            MappingProxyType(dict(self.approval_routes)),
        )


@dataclass(frozen=True)
class InputLineage:
    """Lineage record for an input consumed by a compliance check."""

    key: str
    value: Any
    source: str
    unit: str | None = None
    field_id: str | None = None
    source_file_id: str | None = None
    source_page: int | None = None
    validation_status: str | None = None
    as_on_date: date | None = None
    timestamp: datetime | None = None

    def __post_init__(self) -> None:
        _require_non_empty_str(self.key, "key")
        _require_non_empty_str(self.source, "source")
        _reject_float(self.value, f"InputLineage({self.key}).value")


@dataclass(frozen=True)
class ComplianceTest:
    """Auditable outcome of evaluating one policy rule or check."""

    rule_id: str
    clause_ref: str
    threshold: Decimal | str | None
    actual: Any
    status: ComplianceStatus
    reason: str = ""
    input_lineage: tuple[InputLineage, ...] = ()
    case_id: str = ""
    test_id: str = field(default_factory=lambda: str(uuid4()))
    policy_page: int | None = None
    flags: tuple[str, ...] = ()
    details: Mapping[str, Any] = field(
        default_factory=lambda: MappingProxyType({})
    )
    raises_policy_breach: bool = False
    evaluated_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        _require_non_empty_str(self.rule_id, "rule_id")
        _require_non_empty_str(self.clause_ref, "clause_ref")
        _reject_float(self.threshold, "threshold")
        _reject_float(self.actual, "actual")

        if isinstance(self.status, str) and not isinstance(
            self.status, ComplianceStatus
        ):
            object.__setattr__(self, "status", ComplianceStatus(self.status))
        elif not isinstance(self.status, ComplianceStatus):
            raise TypeError("status must be a ComplianceStatus")

        object.__setattr__(
            self,
            "details",
            MappingProxyType(dict(self.details)),
        )

        if self.evaluated_at.tzinfo is None or self.evaluated_at.utcoffset() is None:
            raise ValueError("evaluated_at must be timezone-aware")


@dataclass(frozen=True)
class RatingRecord:
    """Extracted credit rating record (licensed text is not exported)."""

    agency: str = ""
    rating: str = ""
    outlook: str = ""
    action: str = ""
    rating_date: date | None = None
    rating_kind: str | None = None
    source_document_id: str | None = None
    source_page: int | None = None
    licensed: bool = True
    quoted_text: str | None = None
    raw_text: str | None = None


@dataclass(frozen=True)
class ManualConditionResolution:
    """Reviewer resolution for a manual-review policy condition."""

    rule_id: str
    status: ComplianceStatus
    note: str
    source: str
    reviewer_id: str | None = None
    reviewed_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        _require_non_empty_str(self.rule_id, "rule_id")
        _require_non_empty_str(self.note, "note")
        _require_non_empty_str(self.source, "source")
        if isinstance(self.status, str) and not isinstance(
            self.status, ComplianceStatus
        ):
            object.__setattr__(self, "status", ComplianceStatus(self.status))


@dataclass(frozen=True)
class ExposureSummary:
    """Parsed Capital Market Limits and Exposure summary."""

    document_id: str
    exposure_details: str
    current_exposure: Decimal
    as_on_date: date
    regulatory_limit_percent: Decimal
    internal_limit_percent: Decimal
    limit_utilisation_percent: Decimal
    derived_net_worth: Decimal
    derived_net_worth_label: str = "DERIVED_FROM_EXPOSURE_SUMMARY"
    ignored_empty_rows: int = 0
    unit: str = "INR crore"

    def __post_init__(self) -> None:
        _require_non_empty_str(self.document_id, "document_id")
        _require_non_empty_str(self.exposure_details, "exposure_details")
        _require_decimal(self.current_exposure, "current_exposure")
        _require_decimal(
            self.regulatory_limit_percent, "regulatory_limit_percent"
        )
        _require_decimal(self.internal_limit_percent, "internal_limit_percent")
        _require_decimal(
            self.limit_utilisation_percent, "limit_utilisation_percent"
        )
        _require_decimal(self.derived_net_worth, "derived_net_worth")
        if not isinstance(self.as_on_date, date):
            raise TypeError("as_on_date must be a date")


@dataclass(frozen=True)
class PolicySummary:
    """Aggregate result of evaluate_all for a case."""

    case_id: str
    regime: str
    policy_id: str
    policy_version_label: str
    policy_content_hash: str
    policy_version_confirmed: bool
    automated_conclusion_allowed: bool
    counts_by_status: Mapping[str, int]
    results: tuple[ComplianceTest, ...]
    approval_route: ApprovalRoute | None
    exceptions: tuple[Mapping[str, Any], ...] = ()
    policy_unverified: bool = False
    policy_label: str | None = None
    evaluated_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        _require_non_empty_str(self.case_id, "case_id")
        object.__setattr__(
            self,
            "counts_by_status",
            MappingProxyType(dict(self.counts_by_status)),
        )


@dataclass(frozen=True)
class ResolvedContextInput:
    """Outcome of looking up an input from EvaluationContext."""

    key: str
    value: Any
    status: str  # "OK", "MISSING", "CONFLICT"
    lineage: InputLineage | None = None
    reason: str = ""


@dataclass(frozen=True)
class EvaluationContext:
    """All validated metrics, fields, reviewer inputs and exposure for policy checks."""

    case_id: str
    regime: str = "MAINBOARD"
    policy_version: PolicyVersion | None = None
    policy_version_confirmed: bool = False
    metrics: Mapping[str, CalculatedMetric] = field(
        default_factory=lambda: MappingProxyType({})
    )
    fields: Mapping[str, EffectiveFieldValue] = field(
        default_factory=lambda: MappingProxyType({})
    )
    reviewer_inputs: Mapping[str, Any] = field(
        default_factory=lambda: MappingProxyType({})
    )
    rating: RatingRecord | None = None
    exposure: ExposureSummary | None = None
    reference_exposure: Decimal | None = None
    manual_resolutions: Mapping[str, ManualConditionResolution] = field(
        default_factory=lambda: MappingProxyType({})
    )
    price_band_status: str = "verified"
    price_snapshot_timestamp: datetime | None = None
    price_snapshot_is_stale: bool = False
    snapshot_max_age_hours: int = 24
    flags: Mapping[str, Any] = field(
        default_factory=lambda: MappingProxyType({})
    )
    as_of: datetime | None = None
    reference_date: date | None = None
    field_history: tuple[EffectiveFieldValue, ...] = ()

    def __post_init__(self) -> None:
        _require_non_empty_str(self.case_id, "case_id")
        if self.regime not in ALLOWED_REGIMES:
            raise ValueError(f"Unsupported regime: {self.regime!r}")

        if self.reference_date is not None and not isinstance(self.reference_date, date):
            raise TypeError("reference_date must be date or None")

        object.__setattr__(self, "field_history", tuple(self.field_history))

        if self.reference_exposure is not None:
            _require_decimal(self.reference_exposure, "reference_exposure")

        for k, v in self.reviewer_inputs.items():
            if isinstance(v, float):
                raise TypeError(
                    f"reviewer_inputs[{k!r}] must not be float; use Decimal"
                )
            if isinstance(v, (list, tuple)):
                for idx, item in enumerate(v):
                    if isinstance(item, float):
                        raise TypeError(
                            f"reviewer_inputs[{k!r}][{idx}] must not be float; use Decimal"
                        )

        # Allow policy_version_confirmed to also be passed as a reviewer input.
        confirmed = self.policy_version_confirmed or bool(
            self.reviewer_inputs.get("policy_version_confirmed", False)
        )
        object.__setattr__(self, "policy_version_confirmed", confirmed)
        object.__setattr__(self, "metrics", MappingProxyType(dict(self.metrics)))
        object.__setattr__(self, "fields", MappingProxyType(dict(self.fields)))
        object.__setattr__(
            self,
            "reviewer_inputs",
            MappingProxyType(dict(self.reviewer_inputs)),
        )
        object.__setattr__(
            self,
            "manual_resolutions",
            MappingProxyType(dict(self.manual_resolutions)),
        )
        object.__setattr__(self, "flags", MappingProxyType(dict(self.flags)))

    def get_metric(self, metric_key: str) -> CalculatedMetric | None:
        return self.metrics.get(metric_key)

    def get_field(self, field_key: str) -> EffectiveFieldValue | None:
        return self.fields.get(field_key)

    def get_reviewer_input(self, key: str, default: Any = None) -> Any:
        return self.reviewer_inputs.get(key, default)

    def resolve_input(self, key: str) -> ResolvedContextInput:
        """Resolve an input from reviewer_inputs, metrics, fields, rating or exposure."""

        if key in self.reviewer_inputs:
            val = self.reviewer_inputs[key]
            if val is None or (isinstance(val, (list, tuple)) and len(val) == 0):
                return ResolvedContextInput(
                    key=key,
                    value=None,
                    status="MISSING",
                    reason=f"Reviewer input {key} is missing",
                )
            return ResolvedContextInput(
                key=key,
                value=val,
                status="OK",
                lineage=InputLineage(key=key, value=val, source="reviewer"),
            )

        if key in self.metrics:
            metric = self.metrics[key]
            if metric.status == "BLOCKED" or metric.result is None:
                status = (
                    "CONFLICT"
                    if metric.reason_code == "BLOCKED_INPUT"
                    else "MISSING"
                )
                return ResolvedContextInput(
                    key=key,
                    value=None,
                    status=status,
                    reason=f"Metric {key} is blocked ({metric.reason_code})",
                )
            return ResolvedContextInput(
                key=key,
                value=metric.result,
                status="OK",
                lineage=InputLineage(
                    key=key,
                    value=metric.result,
                    source="calculated",
                    unit=metric.unit,
                ),
            )

        if key in self.fields:
            rec = self.fields[key]
            if rec.validation_status in _CONFLICT_FIELD_STATUSES:
                return ResolvedContextInput(
                    key=key,
                    value=None,
                    status="CONFLICT",
                    reason=f"Field {key} has unresolved conflict",
                )
            if rec.validation_status in _MISSING_FIELD_STATUSES or rec.value is None:
                return ResolvedContextInput(
                    key=key,
                    value=None,
                    status="MISSING",
                    reason=f"Field {key} is {rec.validation_status}",
                )
            return ResolvedContextInput(
                key=key,
                value=rec.value,
                status="OK",
                lineage=InputLineage(
                    key=key,
                    value=rec.value,
                    source="extracted",
                    unit=rec.unit,
                    field_id=rec.field_id,
                    source_file_id=rec.source_file_id,
                    source_page=rec.source_page,
                    validation_status=rec.validation_status,
                ),
            )

        if key == "current_exposure" and self.exposure is not None:
            return ResolvedContextInput(
                key=key,
                value=self.exposure.current_exposure,
                status="OK",
                lineage=InputLineage(
                    key=key,
                    value=self.exposure.current_exposure,
                    source="exposure_summary",
                    unit=self.exposure.unit,
                    source_file_id=self.exposure.document_id,
                    as_on_date=self.exposure.as_on_date,
                ),
            )

        if key == "issuer_rating" and self.rating is not None and self.rating.rating:
            return ResolvedContextInput(
                key=key,
                value=self.rating.rating,
                status="OK",
                lineage=InputLineage(
                    key=key,
                    value=self.rating.rating,
                    source="rating_rationale",
                    source_file_id=self.rating.source_document_id,
                    source_page=self.rating.source_page,
                ),
            )

        if (
            key == "issuer_rating_outlook"
            and self.rating is not None
            and self.rating.outlook
        ):
            return ResolvedContextInput(
                key=key,
                value=self.rating.outlook,
                status="OK",
                lineage=InputLineage(
                    key=key,
                    value=self.rating.outlook,
                    source="rating_rationale",
                    source_file_id=self.rating.source_document_id,
                    source_page=self.rating.source_page,
                ),
            )

        return ResolvedContextInput(
            key=key,
            value=None,
            status="MISSING",
            reason=f"Required input {key} is missing",
        )
