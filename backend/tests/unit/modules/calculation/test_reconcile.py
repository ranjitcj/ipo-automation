
from dataclasses import FrozenInstanceError
from decimal import Decimal

import pytest

from app.core.periods import Period, PeriodKind
from app.modules.calculation.models import (
    CalculatedMetric,
    ResolvedInput,
)
from app.modules.calculation.reconcile import (
    ADDED,
    REMOVED,
    CHANGED,
    UNCHANGED,
    RECON_BLOCKED,
    RECON_MATCH,
    RECON_MISMATCH,
    RECON_NOT_COMPARABLE,
    InputDelta,
    MetricIdentity,
    MetricReconciliation,
    ReconResult,
    ReconciliationReport,
    reconcile_metrics,
    reconcile_with_reported,
)


CASE_ID = "CASE-001"
FORMULA_ID = "REVENUE_GROWTH"


@pytest.fixture
def period():
    return Period(
        kind=PeriodKind.ANNUAL,
        start_date=None,
        end_date=None,
        months=12,
        label="FY2026",
    )

@pytest.fixture
def resolved_input(period):
    return ResolvedInput(
        input_name="revenue",
        field_key="revenue",
        value=Decimal("100.00"),
        unit="INR_CRORE",
        period=period,
        field_id="FIELD-001",
        source_file_id="FILE-001",
        source_page=10,
        validation_status="verified",
    )


@pytest.fixture
def metric_factory(period):
    def create(
        metric_id="METRIC-001",
        result=Decimal("100.00"),
        status="CALCULATED",
        reason_code=None,
        inputs=(),
        display_result=None,
        formula_id=FORMULA_ID,
        unit="INR_CRORE",
        formula_text="revenue",
        catalogue_version="v1",
    ):
        return CalculatedMetric(
            metric_id=metric_id,
            case_id=CASE_ID,
            formula_id=formula_id,
            period=period,
            result=result,
            display_result=(
                display_result
                if display_result is not None
                else result
            ),
            formula_text=formula_text,
            inputs=tuple(inputs),
            unit=unit,
            status=status,
            reason_code=reason_code,
            catalogue_version=catalogue_version,
        )

    return create


def test_metric_identity_ignores_metric_id(
    metric_factory,
):
    before = metric_factory(metric_id="OLD-ID")
    after = metric_factory(metric_id="NEW-ID")

    assert (
        MetricIdentity.from_metric(before)
        == MetricIdentity.from_metric(after)
    )


def test_metric_identity_requires_case_id():
    with pytest.raises(ValueError):
        MetricIdentity(
            case_id=" ",
            formula_id=FORMULA_ID,
            period=None,
        )


def test_input_delta_rejects_non_decimal_values():
    with pytest.raises(TypeError):
        InputDelta(
            field_key="revenue",
            before=100.0,
            after=Decimal("110"),
            difference=Decimal("10"),
        )


def test_reconciliation_report_is_immutable(
    metric_factory,
):
    report = reconcile_metrics(
        before_metrics=[metric_factory()],
        after_metrics=[metric_factory()],
        case_id=CASE_ID,
    )

    with pytest.raises(FrozenInstanceError):
        report.case_id = "OTHER"


def test_unchanged_metrics(
    metric_factory,
):
    before = metric_factory(
        metric_id="OLD-ID",
    )
    after = metric_factory(
        metric_id="NEW-ID",
    )

    report = reconcile_metrics(
        [before],
        [after],
        CASE_ID,
    )

    assert report.total_before == 1
    assert report.total_after == 1
    assert report.unchanged_count == 1
    assert report.changed_count == 0
    assert report.added_count == 0
    assert report.removed_count == 0

    result = report.reconciliations[0]

    assert result.status == UNCHANGED
    assert result.before_metric_id == "OLD-ID"
    assert result.after_metric_id == "NEW-ID"
    assert result.absolute_difference == Decimal("0.00")


def test_changed_metric_detects_exact_decimal_difference(
    metric_factory,
):
    before = metric_factory(
        result=Decimal("100.123456"),
    )
    after = metric_factory(
        metric_id="METRIC-002",
        result=Decimal("125.654321"),
    )

    report = reconcile_metrics(
        [before],
        [after],
        CASE_ID,
    )

    result = report.reconciliations[0]

    assert result.status == CHANGED
    assert result.absolute_difference == Decimal("25.530865")
    assert report.changed_count == 1


def test_added_metric(metric_factory):
    after = metric_factory()

    report = reconcile_metrics(
        [],
        [after],
        CASE_ID,
    )

    assert report.added_count == 1
    assert report.removed_count == 0
    assert report.total_before == 0
    assert report.total_after == 1

    result = report.reconciliations[0]

    assert result.status == ADDED
    assert result.before_metric_id is None
    assert result.after_metric_id == after.metric_id


def test_removed_metric(metric_factory):
    before = metric_factory()

    report = reconcile_metrics(
        [before],
        [],
        CASE_ID,
    )

    assert report.removed_count == 1
    assert report.added_count == 0

    result = report.reconciliations[0]

    assert result.status == REMOVED
    assert result.before_metric_id == before.metric_id
    assert result.after_metric_id is None


def test_input_value_change_is_detected(
    metric_factory,
    resolved_input,
    period,
):
    updated_input = ResolvedInput(
        input_name="revenue",
        field_key="revenue",
        value=Decimal("120.00"),
        unit="INR_CRORE",
        period=period,
        field_id="FIELD-001",
        source_file_id="FILE-001",
        source_page=10,
        validation_status="verified",
    )

    before = metric_factory(
        inputs=(resolved_input,),
    )

    after = metric_factory(
        metric_id="METRIC-002",
        inputs=(updated_input,),
    )

    report = reconcile_metrics(
        [before],
        [after],
        CASE_ID,
    )

    result = report.reconciliations[0]

    assert result.status == CHANGED
    assert result.changed_field_keys == ("revenue",)
    assert len(result.input_deltas) == 1

    delta = result.input_deltas[0]

    assert delta.field_key == "revenue"
    assert delta.before == Decimal("100.00")
    assert delta.after == Decimal("120.00")
    assert delta.difference == Decimal("20.00")


def test_input_override_change_is_detected(
    metric_factory,
    resolved_input,
    period,
):
    overridden = ResolvedInput(
        input_name="revenue",
        field_key="revenue",
        value=Decimal("100.00"),
        unit="INR_CRORE",
        period=period,
        field_id="FIELD-001",
        source_file_id="FILE-001",
        source_page=10,
        validation_status="overridden",
        override_id="OVERRIDE-001",
    )

    before = metric_factory(
        inputs=(resolved_input,),
    )

    after = metric_factory(
        metric_id="METRIC-002",
        inputs=(overridden,),
    )

    report = reconcile_metrics(
        [before],
        [after],
        CASE_ID,
    )

    delta = report.reconciliations[0].input_deltas[0]

    assert delta.before_override_id is None
    assert delta.after_override_id == "OVERRIDE-001"


def test_input_lineage_change_is_detected(
    metric_factory,
    resolved_input,
    period,
):
    updated_input = ResolvedInput(
        input_name="revenue",
        field_key="revenue",
        value=Decimal("100.00"),
        unit="INR_CRORE",
        period=period,
        field_id="FIELD-002",
        source_file_id="FILE-002",
        source_page=12,
        validation_status="verified",
    )

    before = metric_factory(
        inputs=(resolved_input,),
    )

    after = metric_factory(
        metric_id="METRIC-002",
        inputs=(updated_input,),
    )

    report = reconcile_metrics(
        [before],
        [after],
        CASE_ID,
    )

    result = report.reconciliations[0]

    assert result.status == CHANGED

    delta = result.input_deltas[0]

    assert delta.before_field_id == "FIELD-001"
    assert delta.after_field_id == "FIELD-002"


def test_status_transition_is_detected(
    metric_factory,
):
    before = metric_factory(
        result=Decimal("100"),
        status="CALCULATED",
    )

    after = metric_factory(
        metric_id="METRIC-002",
        result=None,
        display_result=None,
        status="BLOCKED",
        reason_code="MISSING_INPUT",
    )

    report = reconcile_metrics(
        [before],
        [after],
        CASE_ID,
    )

    result = report.reconciliations[0]

    assert result.status == CHANGED
    assert result.before_status == "CALCULATED"
    assert result.after_status == "BLOCKED"
    assert report.status_changed_count == 1


def test_reason_code_change_is_detected(
    metric_factory,
):
    before = metric_factory(
        result=None,
        display_result=None,
        status="BLOCKED",
        reason_code="MISSING_INPUT",
    )

    after = metric_factory(
        metric_id="METRIC-002",
        result=None,
        display_result=None,
        status="BLOCKED",
        reason_code="BLOCKED_INPUT",
    )

    report = reconcile_metrics(
        [before],
        [after],
        CASE_ID,
    )

    result = report.reconciliations[0]

    assert result.status == CHANGED
    assert result.before_reason_code == "MISSING_INPUT"
    assert result.after_reason_code == "BLOCKED_INPUT"


def test_display_result_change_is_detected(
    metric_factory,
):
    before = metric_factory(
        result=Decimal("100.123"),
        display_result=Decimal("100.12"),
    )

    after = metric_factory(
        metric_id="METRIC-002",
        result=Decimal("100.123"),
        display_result=Decimal("100.13"),
    )

    report = reconcile_metrics(
        [before],
        [after],
        CASE_ID,
    )

    assert report.reconciliations[0].status == CHANGED
    assert report.reconciliations[0].absolute_difference == Decimal("0.000")


def test_formula_change_creates_added_and_removed_metrics(
    metric_factory,
):
    before = metric_factory(
        formula_id="OLD_FORMULA",
    )

    after = metric_factory(
        metric_id="METRIC-002",
        formula_id="NEW_FORMULA",
    )

    report = reconcile_metrics(
        [before],
        [after],
        CASE_ID,
    )

    assert report.removed_count == 1
    assert report.added_count == 1


def test_duplicate_metric_identity_is_rejected(
    metric_factory,
):
    first = metric_factory(metric_id="METRIC-001")
    second = metric_factory(metric_id="METRIC-002")

    with pytest.raises(ValueError, match="Duplicate"):
        reconcile_metrics(
            [first, second],
            [],
            CASE_ID,
        )


def test_mixed_case_ids_are_rejected(
    metric_factory,
    period,
):
    other_case_metric = CalculatedMetric(
        metric_id="METRIC-002",
        case_id="OTHER-CASE",
        formula_id=FORMULA_ID,
        period=period,
        result=Decimal("100"),
        display_result=Decimal("100"),
        formula_text="revenue",
        inputs=(),
        unit="INR_CRORE",
        status="CALCULATED",
        reason_code=None,
        catalogue_version="v1",
    )

    with pytest.raises(ValueError, match="another case"):
        reconcile_metrics(
            [other_case_metric],
            [],
            CASE_ID,
        )


def test_invalid_snapshot_type_is_rejected():
    with pytest.raises(TypeError):
        reconcile_metrics(
            "invalid",
            [],
            CASE_ID,
        )


def test_invalid_metric_type_is_rejected():
    with pytest.raises(TypeError):
        reconcile_metrics(
            ["invalid"],
            [],
            CASE_ID,
        )


def test_empty_snapshots_produce_empty_report():
    report = reconcile_metrics(
        [],
        [],
        CASE_ID,
    )

    assert report.reconciliations == ()
    assert report.total_before == 0
    assert report.total_after == 0
    assert report.changed_count == 0
    assert report.unchanged_count == 0


# =========================================================
# 3.12 reconcile_with_reported()
# =========================================================


def test_3_12_t1_exact_match_within_tolerance(metric_factory):
    metric = metric_factory(
        formula_id="ebitda_margin",
        result=Decimal("28.84679"),
        display_result=Decimal("28.85"),
    )

    res = reconcile_with_reported(
        metric=metric,
        reported_value=Decimal("28.85"),
        tolerance=Decimal("0.01"),
    )

    assert isinstance(res, ReconResult)
    assert res.status == RECON_MATCH
    assert res.difference == Decimal("0.00")
    assert res.note is None
    assert res.exception_type is None


def test_3_12_t2_differs_by_0_01_matches_with_rounding_note(metric_factory):
    metric = metric_factory(
        formula_id="gross_profit",
        result=Decimal("100.00"),
        display_result=Decimal("100.00"),
    )

    res = reconcile_with_reported(
        metric=metric,
        reported_value=Decimal("100.01"),
        tolerance=Decimal("0.01"),
    )

    assert res.status == RECON_MATCH
    assert res.difference == Decimal("0.01")
    assert res.note == "rounding"


def test_3_12_t3_differs_by_0_5_returns_mismatch(metric_factory):
    metric = metric_factory(
        formula_id="ebitda_margin",
        result=Decimal("28.85"),
        display_result=Decimal("28.85"),
    )

    res = reconcile_with_reported(
        metric=metric,
        reported_value=Decimal("29.35"),
        tolerance=Decimal("0.01"),
    )

    assert res.status == RECON_MISMATCH
    assert res.difference == Decimal("0.50")
    assert res.exception_type == "CONFLICT"


def test_3_12_t4_reported_none_returns_not_comparable(metric_factory):
    metric = metric_factory(
        formula_id="ebitda_margin",
        result=Decimal("28.85"),
        display_result=Decimal("28.85"),
    )

    res = reconcile_with_reported(
        metric=metric,
        reported_value=None,
        tolerance=Decimal("0.01"),
    )

    assert res.status == RECON_NOT_COMPARABLE
    assert res.difference is None


def test_3_12_blocked_metric_returns_blocked(metric_factory):
    metric = metric_factory(
        status="BLOCKED",
        result=None,
        display_result=None,
        reason_code="MISSING_INPUT",
    )

    res = reconcile_with_reported(
        metric=metric,
        reported_value=Decimal("28.85"),
        tolerance=Decimal("0.01"),
    )

    assert res.status == RECON_BLOCKED
    assert res.reason_code == "MISSING_INPUT"


def test_3_12_rejects_negative_tolerance_and_float_reported(metric_factory):
    metric = metric_factory()

    with pytest.raises(ValueError):
        reconcile_with_reported(metric, Decimal("100.00"), Decimal("-0.01"))

    with pytest.raises(TypeError):
        reconcile_with_reported(metric, 100.0, Decimal("0.01"))
