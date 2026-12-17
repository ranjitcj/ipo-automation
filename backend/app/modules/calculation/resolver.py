
"""
Input resolver for UC2 IPO calculation engine.

Responsibilities:
- Resolve declared formula inputs from validated field values.
- Apply period offsets through the field repository.
- Respect reviewer overrides.
- Preserve complete source lineage.
- Block missing and unresolved-conflict inputs.
- Retain low-confidence validation status.

The resolver never reads raw documents or performs calculations.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol, runtime_checkable

from app.core.exceptions import IncompatibleUnits, UnknownUnit
from app.core.periods import Period
from app.core.units import normalize_unit

from app.modules.calculation.catalogue import CatalogueError

from app.modules.calculation.models import (
    CalculationReason,
    ExceptionStatus,
    FormulaDefinition,
    ResolvedInput,
)


# =========================================================
# Repository result model
# =========================================================


@dataclass(frozen=True)
class EffectiveFieldValue:
    """
    Effective validated field value returned by the repository.

    value may be None when the field is unavailable or unresolved.
    """

    field_key: str
    value: Decimal | None
    unit: str
    period: Period
    field_id: str | None

    source_file_id: str | None = None
    source_page: int | None = None

    validation_status: str = "verified"
    override_id: str | None = None


# =========================================================
# Repository interface
# =========================================================


@runtime_checkable
class FieldReader(Protocol):

    def has_field_key(self, field_key: str) -> bool:
        """Return whether the field key exists in the field catalogue."""
        ...

    def get_effective_value(
        self,
        case_id: str,
        field_key: str,
        period: Period,
        period_offset: int = 0,
    ) -> EffectiveFieldValue | None:
        """
        Return the effective validated field value.

        The repository must:
        - Apply reviewer overrides.
        - Resolve the requested period offset.
        - Return the actual reporting period.
        - Preserve source lineage.
        """
        ...


# =========================================================
# Validation status constants
# =========================================================


_MISSING_STATUSES = {
    "not_available",
    "not_yet_determined",
}

_CONFLICT_STATUSES = {
    "conflict",
}

_ALLOWED_STATUSES = {
    "extracted_unverified",
    "verified",
    "conflict",
    "low_confidence",
    "not_available",
    "not_yet_determined",
    "overridden",
}


# =========================================================
# Internal validation
# =========================================================


def _validate_repository_record(
    record: EffectiveFieldValue,
    expected_field_key: str,
) -> None:

    if not isinstance(record, EffectiveFieldValue):
        raise TypeError(
            "Field repository must return EffectiveFieldValue"
        )

    if record.field_key != expected_field_key:
        raise ValueError(
            "Repository returned a different field_key"
        )

    if not isinstance(record.period, Period):
        raise TypeError(
            "Repository record must contain a valid Period"
        )

    if not isinstance(record.unit, str) or not record.unit.strip():
        raise ValueError(
            "Repository record must contain a unit"
        )

    if record.validation_status not in _ALLOWED_STATUSES:
        raise ValueError(
            f"Unknown validation status: "
            f"{record.validation_status!r}"
        )

    if record.source_page is not None:
        if (
            isinstance(record.source_page, bool)
            or not isinstance(record.source_page, int)
            or record.source_page <= 0
        ):
            raise ValueError(
                "source_page must be a positive integer"
            )

    if record.value is not None:
        if not isinstance(record.value, Decimal):
            raise TypeError(
                "Repository field value must be Decimal"
            )

        if not record.value.is_finite():
            raise ValueError(
                "Repository field value must be finite"
            )


# =========================================================
# 3.2 resolve_inputs()
# =========================================================


def resolve_inputs(
    formula: FormulaDefinition,
    case_id: str,
    period: Period,
    field_reader: FieldReader,
) -> list[ResolvedInput] | ExceptionStatus:
    """
    Resolve all inputs declared by a formula.

    Behaviour:
    - Uses the effective repository value, including overrides.
    - Applies each FormulaInput.period_offset.
    - Returns MISSING_INPUT for unavailable values.
    - Returns BLOCKED_INPUT for unresolved conflicts.
    - Retains low-confidence inputs with their original status.
    - Preserves source lineage for every resolved input.

    Returns:
        List[ResolvedInput] when every required input is available.

        ExceptionStatus when an input is missing or blocked.

    Raises:
        CatalogueError: If a formula references an unknown field key.
        TypeError / ValueError: If repository data violates its contract.
    """

    if not isinstance(formula, FormulaDefinition):
        raise TypeError(
            "formula must be a FormulaDefinition"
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

    resolved_inputs: list[ResolvedInput] = []

    for formula_input in formula.inputs:

        field_key = formula_input.field_key

        # -------------------------------------------------
        # Validate field catalogue reference
        # -------------------------------------------------

        if not field_reader.has_field_key(field_key):
            raise CatalogueError(
                f"Unknown field_key in formula "
                f"{formula.formula_id!r}: {field_key!r}"
            )

        # -------------------------------------------------
        # Retrieve effective field value
        # -------------------------------------------------

        record = field_reader.get_effective_value(
            case_id=case_id,
            field_key=field_key,
            period=period,
            period_offset=formula_input.period_offset,
        )

        if record is None:
            return ExceptionStatus(
                reason_code=CalculationReason.MISSING_INPUT,
                field_key=field_key,
                message=(
                    f"No effective value found for "
                    f"{field_key} at period offset "
                    f"{formula_input.period_offset}"
                ),
            )

        _validate_repository_record(
            record,
            field_key,
        )

        # -------------------------------------------------
        # Missing values
        # -------------------------------------------------

        if record.validation_status in _MISSING_STATUSES:
            return ExceptionStatus(
                reason_code=CalculationReason.MISSING_INPUT,
                field_key=field_key,
                message=(
                    f"Required field {field_key} has status "
                    f"{record.validation_status}"
                ),
            )

        # -------------------------------------------------
        # Unresolved conflicts
        # -------------------------------------------------

        if record.validation_status in _CONFLICT_STATUSES:
            return ExceptionStatus(
                reason_code=CalculationReason.BLOCKED_INPUT,
                field_key=field_key,
                message=(
                    f"Field {field_key} has an unresolved conflict"
                ),
            )

        # -------------------------------------------------
        # A resolved value must exist
        # -------------------------------------------------

        if record.value is None:
            return ExceptionStatus(
                reason_code=CalculationReason.MISSING_INPUT,
                field_key=field_key,
                message=(
                    f"Field {field_key} has no effective numeric value"
                ),
            )

        if not record.field_id:
            raise ValueError(
                f"Resolved field {field_key} has no field_id"
            )

        # -------------------------------------------------
        # Unit conversion with original lineage (R-15)
        # -------------------------------------------------

        original_value = record.value
        original_unit = record.unit
        resolved_value = record.value
        resolved_unit = record.unit

        if formula_input.expected_unit is not None:
            target_unit = formula_input.expected_unit
            if original_unit != target_unit:
                try:
                    resolved_value = normalize_unit(
                        original_value,
                        original_unit,
                        target_unit,
                    )
                    resolved_unit = target_unit
                except (IncompatibleUnits, UnknownUnit) as exc:
                    return ExceptionStatus(
                        reason_code=CalculationReason.BLOCKED_INPUT,
                        field_key=field_key,
                        message=(
                            f"Unit conversion failed for {field_key}: "
                            f"{original_unit!r} -> {target_unit!r}: {exc}"
                        ),
                    )

        # -------------------------------------------------
        # Preserve full lineage
        # -------------------------------------------------

        resolved_inputs.append(
            ResolvedInput(
                input_name=formula_input.input_name,
                field_key=field_key,
                value=resolved_value,
                unit=resolved_unit,
                period=record.period,
                field_id=record.field_id,
                source_file_id=record.source_file_id,
                source_page=record.source_page,
                validation_status=record.validation_status,
                override_id=record.override_id,
                original_value=original_value,
                original_unit=original_unit,
            )
        )

    return resolved_inputs
