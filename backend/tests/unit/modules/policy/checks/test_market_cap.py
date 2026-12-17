"""Unit tests for 4.4 check_post_issue_market_cap (checks/market_cap.py)."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app.core.enums import ComplianceStatus
from app.core.periods import parse_period
from app.modules.calculation.models import CalculatedMetric
from app.modules.policy.checks.market_cap import check_post_issue_market_cap
from app.modules.policy.models import EvaluationContext


FY26 = parse_period("FY26")


def _mcap_metric(fid: str, value: Decimal) -> CalculatedMetric:
    return CalculatedMetric(
        metric_id=f"m_{fid}",
        case_id="TONBO",
        formula_id=fid,
        period=FY26,
        result=value,
        display_result=value,
        formula_text="price * shares / 10000000",
        inputs=(),
        unit="INR crore",
        status="CALCULATED",
        reason_code=None,
        catalogue_version="v1",
    )


def test_4_4_t1_floor_and_cap_pass():
    ctx = EvaluationContext(
        case_id="TONBO",
        policy_version_confirmed=True,
        metrics={
            "post_offer_market_cap_floor": _mcap_metric("post_offer_market_cap", Decimal("3809.26")),
            "post_offer_market_cap_cap": _mcap_metric("post_offer_market_cap", Decimal("4009.75")),
        },
    )
    res = check_post_issue_market_cap(ctx)
    assert res.status == ComplianceStatus.PASS
    assert res.actual["floor"] == Decimal("3809.26")
    assert res.actual["cap"] == Decimal("4009.75")


def test_4_4_t2_floor_exactly_2000_passes():
    ctx = EvaluationContext(
        case_id="BOUNDARY",
        policy_version_confirmed=True,
        metrics={
            "post_offer_market_cap_floor": _mcap_metric("post_offer_market_cap", Decimal("2000.00")),
            "post_offer_market_cap_cap": _mcap_metric("post_offer_market_cap", Decimal("2200.00")),
        },
    )
    res = check_post_issue_market_cap(ctx)
    assert res.status == ComplianceStatus.PASS


def test_4_4_t3_floor_below_and_cap_above_returns_conditional():
    ctx = EvaluationContext(
        case_id="COND",
        policy_version_confirmed=True,
        metrics={
            "post_offer_market_cap_floor": _mcap_metric("post_offer_market_cap", Decimal("1999.99")),
            "post_offer_market_cap_cap": _mcap_metric("post_offer_market_cap", Decimal("2100.00")),
        },
    )
    res = check_post_issue_market_cap(ctx)
    assert res.status == ComplianceStatus.CONDITIONAL
    assert "floor" in res.reason.lower()


def test_4_4_t4_price_band_not_yet_determined_blocks():
    ctx = EvaluationContext(
        case_id="BLOCKED",
        policy_version_confirmed=True,
        price_band_status="not_yet_determined",
    )
    res = check_post_issue_market_cap(ctx)
    assert res.status == ComplianceStatus.BLOCKED


def test_4_4_stale_snapshot_flags_result_and_both_fail_raises_breach():
    now = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)
    stale_ts = now - timedelta(hours=48)
    ctx = EvaluationContext(
        case_id="STALE",
        policy_version_confirmed=True,
        metrics={
            "post_offer_market_cap_floor": _mcap_metric("post_offer_market_cap", Decimal("1500")),
            "post_offer_market_cap_cap": _mcap_metric("post_offer_market_cap", Decimal("1800")),
        },
        price_snapshot_timestamp=stale_ts,
        as_of=now,
    )
    res = check_post_issue_market_cap(ctx)
    assert res.status == ComplianceStatus.FAIL
    assert res.raises_policy_breach is True
    assert "STALE" in res.flags
    assert res.details["snapshot_timestamp"] == stale_ts.isoformat()
