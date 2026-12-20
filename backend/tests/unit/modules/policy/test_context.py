"""Unit tests for R-8 build_evaluation_context (backend/app/modules/policy/context.py)."""

from datetime import date
from decimal import Decimal

from app.modules.calculation.catalogue import load_formula_catalogue
from app.modules.calculation.engine import calculate_metric
from app.modules.calculation.models import CalculatedMetric
from app.modules.policy.context import build_evaluation_context
from app.modules.policy.models import ExposureSummary
from tests.fixtures.tonbo.synthetic_unverified import (
    FY24,
    FY25,
    FY26,
    TONBO_CASE_ID,
    TonboFieldReader,
)
from tests.unit.modules.calculation.test_field_catalogue import PROD_FORMULA_CAT


def test_r8_build_evaluation_context_from_fixture_store():
    reader = TonboFieldReader()
    catalogue = load_formula_catalogue(PROD_FORMULA_CAT)
    mcap = calculate_metric(
        catalogue=catalogue,
        formula_id="post_offer_market_cap",
        case_id=TONBO_CASE_ID,
        period=FY26,
        field_reader=reader,
    )
    exposure = ExposureSummary(
        document_id="exp_slide_2026",
        exposure_details="Capital market exposure",
        current_exposure=Decimal("902.71"),
        as_on_date=date(2026, 9, 30),
        regulatory_limit_percent=Decimal("40"),
        internal_limit_percent=Decimal("15"),
        limit_utilisation_percent=Decimal("4.41"),
        derived_net_worth=Decimal("20469.61"),
    )

    ctx = build_evaluation_context(
        case_id=TONBO_CASE_ID,
        policy_version_confirmed=True,
        field_reader=reader,
        field_keys=("revenue_from_operations", "profit_after_tax", "post_issue_equity_shares"),
        periods=(FY24, FY25, FY26),
        metrics=(mcap,),
        case_inputs={"proposed_amount": Decimal("595")},
        exposure=exposure,
        reference_date=date(2026, 10, 15),
    )

    assert ctx.case_id == TONBO_CASE_ID
    assert ctx.resolve_input("proposed_amount").value == Decimal("595")
    assert ctx.resolve_input("post_offer_market_cap").status == "OK"
    assert ctx.resolve_input("current_exposure").value == Decimal("902.71")
    assert ctx.reference_date == date(2026, 10, 15)
    assert len(ctx.field_history) > 0


def test_r8_missing_or_blocked_metric_stays_missing_in_context_not_zero():
    blocked_metric = CalculatedMetric(
        metric_id="m_missing",
        case_id="CASE-1",
        formula_id="free_float_policy_basis",
        period=FY26,
        result=None,
        display_result=None,
        formula_text="free_float",
        inputs=(),
        unit="percent",
        status="BLOCKED",
        reason_code="MISSING_INPUT",
        catalogue_version="v1",
    )

    ctx = build_evaluation_context(
        case_id="CASE-1",
        policy_version_confirmed=True,
        metrics=[blocked_metric],
    )

    ff_res = ctx.resolve_input("free_float_policy_basis")
    mcap_res = ctx.resolve_input("post_offer_market_cap")
    assert ff_res.status == "MISSING"
    assert ff_res.value is None
    assert mcap_res.status == "MISSING"
    assert mcap_res.value is None
    from dataclasses import replace
    from datetime import timedelta
    older = replace(blocked_metric, metric_id="older", period=FY25,
                    computed_at=blocked_metric.computed_at + timedelta(days=1))
    ctx = build_evaluation_context("CASE-1", metrics=[blocked_metric, older])
    assert ctx.metrics["free_float_policy_basis"].period == FY26
