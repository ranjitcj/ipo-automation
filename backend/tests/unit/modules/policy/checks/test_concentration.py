"""Unit tests for 4.8 check_allotment_concentration (checks/concentration.py)."""

from decimal import Decimal

from app.core.enums import ComplianceStatus
from app.modules.policy.checks.concentration import check_allotment_concentration
from app.modules.policy.models import EvaluationContext


def test_4_8_t1_25x_returns_23_80_passes():
    ctx = EvaluationContext(
        case_id="TONBO",
        policy_version_confirmed=True,
        reviewer_inputs={
            "proposed_amount": Decimal("595"),
            "oversubscription_multiples": [Decimal("25")],
        },
    )
    res = check_allotment_concentration(ctx)
    assert res.status == ComplianceStatus.PASS
    assert res.actual == Decimal("23.80")
    assert "EXISTING_GROUP_ALLOTMENT_DEFAULTED_TO_ZERO" in res.flags


def test_4_8_t2_11_9x_boundary_50_00_passes():
    ctx = EvaluationContext(
        case_id="TONBO",
        policy_version_confirmed=True,
        reviewer_inputs={
            "proposed_amount": Decimal("595"),
            "oversubscription_multiples": [Decimal("11.9")],
        },
    )
    res = check_allotment_concentration(ctx)
    assert res.status == ComplianceStatus.PASS
    assert res.actual == Decimal("50")


def test_4_8_t3_11_8x_exceeds_50_fails():
    ctx = EvaluationContext(
        case_id="TONBO",
        policy_version_confirmed=True,
        reviewer_inputs={
            "proposed_amount": Decimal("595"),
            "oversubscription_multiples": [Decimal("11.8")],
        },
    )
    res = check_allotment_concentration(ctx)
    assert res.status == ComplianceStatus.FAIL
    assert res.actual > Decimal("50")


def test_4_8_t4_existing_group_allotment_30_cr_at_25x_fails():
    ctx = EvaluationContext(
        case_id="TONBO",
        policy_version_confirmed=True,
        reviewer_inputs={
            "proposed_amount": Decimal("595"),
            "oversubscription_multiples": [Decimal("25")],
            "existing_group_allotment": Decimal("30"),
        },
    )
    res = check_allotment_concentration(ctx)
    assert res.status == ComplianceStatus.FAIL
    assert res.actual == Decimal("53.80")
    assert "EXISTING_GROUP_ALLOTMENT_DEFAULTED_TO_ZERO" not in res.flags


def test_4_8_t5_no_multiple_blocks():
    ctx = EvaluationContext(
        case_id="TONBO",
        policy_version_confirmed=True,
        reviewer_inputs={"proposed_amount": Decimal("595")},
    )
    res = check_allotment_concentration(ctx)
    assert res.status == ComplianceStatus.BLOCKED
    assert "oversubscription_multiples" in res.reason
