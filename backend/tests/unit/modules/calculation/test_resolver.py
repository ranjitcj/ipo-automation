
from decimal import Decimal

import pytest

from app.core.periods import parse_period

from app.modules.calculation.catalogue import CatalogueError

from app.modules.calculation.models import (
    CalculationReason,
    ExceptionStatus,
    FormulaDefinition,
    FormulaInput,
)

from app.modules.calculation.resolver import (
    EffectiveFieldValue,
    resolve_inputs,
)


# =========================================================
# Mock field repository
# =========================================================




class MockFieldReader:

    def __init__(self, records=None, known_fields=None):
        self.records = records or {}

        self.known_fields = (
            set(known_fields)
            if known_fields is not None
            else {
                field_key
                for field_key, _ in self.records
            }
        )

        self.calls = []

    def has_field_key(self, field_key):
        return field_key in self.known_fields

    def get_effective_value(
        self,
        case_id,
        field_key,
        period,
        period_offset=0,
    ):
        self.calls.append({
            "case_id": case_id,
            "field_key": field_key,
            "period": period,
            "period_offset": period_offset,
        })

        return self.records.get(
            (field_key, period_offset)
        )



# =========================================================
# Fixtures
# =========================================================


@pytest.fixture
def fy26():
    return parse_period("FY26")


@pytest.fixture
def formula():
    return FormulaDefinition(
        formula_id="test_margin",
        expression="profit / revenue",
        inputs=(
            FormulaInput(
                input_name="profit",
                field_key="profit_after_tax",
            ),
            FormulaInput(
                input_name="revenue",
                field_key="revenue",
            ),
        ),
        result_unit="ratio",
        display_places=2,
    )


def make_record(
    field_key,
    value,
    status="verified",
    field_id=None,
    offset_period=None,
    override_id=None,
):
    return EffectiveFieldValue(
        field_key=field_key,
        value=value,
        unit="INR crore",
        period=offset_period or parse_period("FY26"),
        field_id=field_id or f"id_{field_key}",
        source_file_id="document_001",
        source_page=12,
        validation_status=status,
        override_id=override_id,
    )


# =========================================================
# 3.2-T1 All inputs resolved with lineage
# =========================================================


def test_all_inputs_resolved_with_lineage(formula, fy26):

    reader = MockFieldReader({
        ("profit_after_tax", 0): make_record(
            "profit_after_tax",
            Decimal("50.00"),
        ),
        ("revenue", 0): make_record(
            "revenue",
            Decimal("350.00"),
        ),
    })

    result = resolve_inputs(
        formula,
        "TONBO-001",
        fy26,
        reader,
    )

    assert isinstance(result, list)
    assert len(result) == 2

    assert result[0].value == Decimal("50.00")
    assert result[1].value == Decimal("350.00")

    assert result[0].field_id == "id_profit_after_tax"
    assert result[0].source_file_id == "document_001"
    assert result[0].source_page == 12
    assert result[0].validation_status == "verified"

    assert reader.calls[0]["case_id"] == "TONBO-001"


# =========================================================
# 3.2-T2 Missing field
# =========================================================


def test_not_available_returns_missing_input(formula, fy26):

    reader = MockFieldReader({
        ("profit_after_tax", 0): make_record(
            "profit_after_tax",
            None,
            status="not_available",
        ),
        ("revenue", 0): make_record(
            "revenue",
            Decimal("350"),
        ),
    })

    result = resolve_inputs(
        formula,
        "TONBO-001",
        fy26,
        reader,
    )

    assert isinstance(result, ExceptionStatus)

    assert result.reason_code == CalculationReason.MISSING_INPUT
    assert result.field_key == "profit_after_tax"


# =========================================================
# 3.2-T3 Unresolved conflict
# =========================================================


def test_unresolved_conflict_returns_blocked_input(
    formula,
    fy26,
):

    reader = MockFieldReader({
        ("profit_after_tax", 0): make_record(
            "profit_after_tax",
            Decimal("50"),
            status="conflict",
        ),
        ("revenue", 0): make_record(
            "revenue",
            Decimal("350"),
        ),
    })

    result = resolve_inputs(
        formula,
        "TONBO-001",
        fy26,
        reader,
    )

    assert isinstance(result, ExceptionStatus)

    assert result.reason_code == CalculationReason.BLOCKED_INPUT
    assert result.field_key == "profit_after_tax"


# =========================================================
# 3.2-T4 Reviewer override
# =========================================================


def test_reviewer_override_is_used(formula, fy26):

    reader = MockFieldReader({
        ("profit_after_tax", 0): make_record(
            "profit_after_tax",
            Decimal("55.00"),
            status="overridden",
            field_id="field_override_001",
            override_id="override_001",
        ),
        ("revenue", 0): make_record(
            "revenue",
            Decimal("350.00"),
        ),
    })

    result = resolve_inputs(
        formula,
        "TONBO-001",
        fy26,
        reader,
    )

    assert isinstance(result, list)

    profit = result[0]

    assert profit.value == Decimal("55.00")
    assert profit.field_id == "field_override_001"
    assert profit.override_id == "override_001"
    assert profit.validation_status == "overridden"


# =========================================================
# Additional: Low-confidence input
# =========================================================


def test_low_confidence_input_is_preserved(formula, fy26):

    reader = MockFieldReader({
        ("profit_after_tax", 0): make_record(
            "profit_after_tax",
            Decimal("50"),
            status="low_confidence",
        ),
        ("revenue", 0): make_record(
            "revenue",
            Decimal("350"),
        ),
    })

    result = resolve_inputs(
        formula,
        "TONBO-001",
        fy26,
        reader,
    )

    assert isinstance(result, list)

    assert result[0].validation_status == "low_confidence"


# =========================================================
# Additional: Previous period offset
# =========================================================


def test_previous_period_offset_is_forwarded(fy26):

    formula = FormulaDefinition(
        formula_id="revenue_growth",
        expression="(current - previous) / previous",
        inputs=(
            FormulaInput(
                input_name="current",
                field_key="revenue",
                period_offset=0,
            ),
            FormulaInput(
                input_name="previous",
                field_key="revenue",
                period_offset=-1,
            ),
        ),
        result_unit="ratio",
        display_places=2,
    )

    fy25 = parse_period("FY25")

    reader = MockFieldReader({
        ("revenue", 0): make_record(
            "revenue",
            Decimal("4690.80"),
            offset_period=fy26,
        ),
        ("revenue", -1): make_record(
            "revenue",
            Decimal("3626.48"),
            offset_period=fy25,
        ),
    })

    result = resolve_inputs(
        formula,
        "TONBO-001",
        fy26,
        reader,
    )

    assert isinstance(result, list)
    assert len(result) == 2

    assert result[0].period.label == "FY26"
    assert result[1].period.label == "FY25"

    assert reader.calls[1]["period_offset"] == -1


# =========================================================
# Additional: No repository record
# =========================================================


def test_missing_repository_record_returns_missing_input(
    formula,
    fy26,
):

    reader = MockFieldReader(
        records={
            ("revenue", 0): make_record(
                "revenue",
                Decimal("350"),
            ),
        },
        known_fields={
            "profit_after_tax",
            "revenue",
        },
    )

    result = resolve_inputs(
        formula,
        "TONBO-001",
        fy26,
        reader,
    )

    assert isinstance(result, ExceptionStatus)
    assert result.reason_code == CalculationReason.MISSING_INPUT
    assert result.field_key == "profit_after_tax"


# =========================================================
# Additional: Unknown field key
# =========================================================


def test_unknown_field_key_raises_catalogue_error(fy26):

    formula = FormulaDefinition(
        formula_id="unknown_test",
        expression="a",
        inputs=(
            FormulaInput(
                input_name="a",
                field_key="unknown_field",
            ),
        ),
        result_unit="ratio",
        display_places=2,
    )

    reader = MockFieldReader(
        records={},
        known_fields=set(),
    )

    with pytest.raises(CatalogueError):
        resolve_inputs(
            formula,
            "TONBO-001",
            fy26,
            reader,
        )


# =========================================================
# Additional: Invalid repository value
# =========================================================


def test_float_repository_value_rejected(formula, fy26):

    reader = MockFieldReader({
        ("profit_after_tax", 0): EffectiveFieldValue(
            field_key="profit_after_tax",
            value=50.5,
            unit="INR crore",
            period=fy26,
            field_id="field_001",
        ),
    })

    with pytest.raises(TypeError):
        resolve_inputs(
            formula,
            "TONBO-001",
            fy26,
            reader,
        )


# =========================================================
# Additional: Not yet determined
# =========================================================


def test_not_yet_determined_returns_missing_input(
    formula,
    fy26,
):

    reader = MockFieldReader({
        ("profit_after_tax", 0): make_record(
            "profit_after_tax",
            None,
            status="not_yet_determined",
        ),
    })

    result = resolve_inputs(
        formula,
        "TONBO-001",
        fy26,
        reader,
    )

    assert isinstance(result, ExceptionStatus)
    assert result.reason_code == CalculationReason.MISSING_INPUT


# =========================================================
# Additional: Empty case ID rejected
# =========================================================


def test_empty_case_id_rejected(formula, fy26):

    reader = MockFieldReader()

    with pytest.raises(ValueError):
        resolve_inputs(
            formula,
            "",
            fy26,
            reader,
        )
