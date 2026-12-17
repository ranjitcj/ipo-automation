
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.core.exceptions import ValidationFailed

from app.modules.calculation.funding import (
    FundingAssumptions,
    FundingModel,
    FundingModelInput,
    FundingPlan,
    compute_funding_requirement,
    compute_affordable_lots,
    compute_funding_balance,
    compute_funding_plan,
    compute_funding_and_return_model,
)


def D(value):
    return Decimal(str(value))


def test_funding_requirement():
    result = compute_funding_requirement(
        lots=2,
        lot_size=21,
        price=D("700"),
    )

    assert result == D("0.00294")


def test_affordable_lots():
    result = compute_affordable_lots(
        available_amount=D("0.005"),
        price=D("700"),
        lot_size=21,
    )

    assert result == 3


def test_affordable_lots_zero_funds():
    result = compute_affordable_lots(
        available_amount=D("0"),
        price=D("700"),
        lot_size=21,
    )

    assert result == 0


def test_funding_balance_surplus():
    balance, shortfall = compute_funding_balance(
        available_amount=D("0.001"),
        required_amount=D("0.0005"),
    )

    assert balance == D("0.0005")
    assert shortfall == D("0")


def test_funding_balance_shortfall():
    balance, shortfall = compute_funding_balance(
        available_amount=D("0.0005"),
        required_amount=D("0.001"),
    )

    assert balance == D("0")
    assert shortfall == D("0.0005")



def test_funding_plan_fully_funded():
    result = compute_funding_plan(
        available_amount=D("0.005"),
        requested_lots=2,
        lot_size=21,
        price=D("700"),
    )

    assert isinstance(result, FundingPlan)
    assert result.status == "FUNDED"
    assert result.reason_code is None
    assert result.requested_shares == 42
    assert result.affordable_lots == 3
    assert result.affordable_shares == 63
    assert result.required_amount == D("0.00294")
    assert result.balance == D("0.00206")
    assert result.shortfall == D("0")




def test_funding_plan_insufficient_funds():
    result = compute_funding_plan(
        available_amount=D("0.005"),
        requested_lots=4,
        lot_size=21,
        price=D("700"),
    )

    assert result.status == "INSUFFICIENT_FUNDS"
    assert result.reason_code == "INSUFFICIENT_FUNDS"
    assert result.affordable_lots == 3
    assert result.affordable_shares == 63
    assert result.required_amount == D("0.00588")
    assert result.balance == D("0")
    assert result.shortfall == D("0.00088")


@pytest.mark.parametrize(
    "available",
    [
        D("-1"),
        D("NaN"),
        D("Infinity"),
    ],
)
def test_invalid_available_amount(available):
    with pytest.raises(ValidationFailed):
        compute_affordable_lots(
            available_amount=available,
            price=D("700"),
            lot_size=21,
        )


def test_float_price_rejected():
    with pytest.raises(TypeError):
        compute_funding_requirement(
            lots=2,
            lot_size=21,
            price=700.0,
        )


def test_zero_price_rejected():
    with pytest.raises(ValidationFailed):
        compute_funding_requirement(
            lots=2,
            lot_size=21,
            price=D("0"),
        )


def test_invalid_lot_size_rejected():
    with pytest.raises(ValidationFailed):
        compute_affordable_lots(
            available_amount=D("1"),
            price=D("700"),
            lot_size=0,
        )


def test_boolean_lots_rejected():
    with pytest.raises(ValidationFailed):
        compute_funding_requirement(
            lots=True,
            lot_size=21,
            price=D("700"),
        )



def test_funding_plan_is_immutable():
    result = compute_funding_plan(
        available_amount=D("0.005"),
        requested_lots=2,
        lot_size=21,
        price=D("700"),
    )

    with pytest.raises(AttributeError):
        result.status = "BLOCKED"


# ---------------------------------------------------------
# 3.10 compute_funding_and_return_model()
# ---------------------------------------------------------

class _StubFundingReader:
    def __init__(self, payload: FundingModelInput):
        self._payload = payload

    def get_funding_inputs(self, case_id: str) -> FundingModelInput:
        return self._payload


def _tonbo_funding_input(**overrides) -> FundingModelInput:
    now = datetime(2026, 10, 19, 10, 0, tzinfo=timezone.utc)
    defaults = dict(
        proposed_amount=D("595"),
        multiples=[D("25"), D("50")],
        price=D("700"),
        lot_size=21,
        post_issue_equity_shares=57282100,
        closing_date=date(2026, 10, 19),
        allotment_date=date(2026, 10, 22),
        fd_rate_percent=D("7.0"),
        treps_rate_percent=D("6.5"),
        gmp_per_share=D("120"),
        gmp_timestamp=now,
        assumptions=FundingAssumptions(
            fd_placement_percent=D("80"),
            current_account_percent=D("20"),
            current_account_days=2,
            annualisation_base_days=365,
        ),
    )
    defaults.update(overrides)
    return FundingModelInput(**defaults)


def test_3_10_t1_days_blocked_from_closing_and_allotment_dates():
    as_of = datetime(2026, 10, 19, 12, 0, tzinfo=timezone.utc)
    model = compute_funding_and_return_model(
        "TONBO-001",
        _tonbo_funding_input(),
        as_of=as_of,
    )

    assert isinstance(model, FundingModel)
    assert model.days_blocked == 3
    assert model.status == "CALCULATED"


def test_3_10_t2_cost_and_return_match_independent_hand_calculation():
    as_of = datetime(2026, 10, 19, 12, 0, tzinfo=timezone.utc)
    model = compute_funding_and_return_model(
        "TONBO-001",
        _StubFundingReader(_tonbo_funding_input()),
        as_of=as_of,
    )

    # Hand calculations:
    # FD cost = 0.80 * 595 * 0.07 * 3 / 365
    expected_fd_cost = (
        D("0.80") * D("595") * D("0.07") * D("3") / D("365")
    )
    # Current-account cost = 0.20 * 595 * 0.065 * 2 / 365
    expected_ca_cost = (
        D("0.20") * D("595") * D("0.065") * D("2") / D("365")
    )
    expected_total_cost = expected_fd_cost + expected_ca_cost

    assert abs(model.fd_placement_line.cost_amount - expected_fd_cost) < D("1e-20")
    assert abs(model.current_account_line.cost_amount - expected_ca_cost) < D("1e-20")
    assert abs(model.total_cost_of_funds - expected_total_cost) < D("1e-20")

    row_25x = model.rows[0]
    assert row_25x.multiple == D("25")
    assert row_25x.pro_rata_shares == 339990
    assert row_25x.gmp_label == "UNOFFICIAL"
    assert row_25x.gmp_timestamp is not None

    # Expected return = 339,990 * 120 / 10^7 = 4.07988 INR crore
    expected_return_25x = D("339990") * D("120") / D("10000000")
    assert row_25x.expected_return == expected_return_25x

    expected_net = expected_return_25x - expected_total_cost
    assert abs(row_25x.net_return - expected_net) < D("1e-20")

    expected_ann_pct = (
        (expected_net / D("595")) * (D("365") / D("3")) * D("100")
    )
    assert abs(row_25x.annualised_return_percent - expected_ann_pct) < D("1e-18")


def test_3_10_t3_missing_treps_rate_blocks_current_account_line():
    as_of = datetime(2026, 10, 19, 12, 0, tzinfo=timezone.utc)
    model = compute_funding_and_return_model(
        "TONBO-001",
        _tonbo_funding_input(treps_rate_percent=None),
        as_of=as_of,
    )

    assert model.fd_placement_line.status == "CALCULATED"
    assert model.current_account_line.status == "BLOCKED"
    assert model.current_account_line.reason_code == "MISSING_TREPS_RATE"
    assert model.total_cost_of_funds is None
    assert model.rows[0].status == "BLOCKED"
    assert model.rows[0].reason_code == "MISSING_TREPS_RATE"


def test_3_10_t4_stale_gmp_snapshot_flags_rows_stale():
    gmp_time = datetime(2026, 10, 17, 10, 0, tzinfo=timezone.utc)
    as_of = gmp_time + timedelta(hours=30)

    model = compute_funding_and_return_model(
        "TONBO-001",
        _tonbo_funding_input(gmp_timestamp=gmp_time),
        as_of=as_of,
    )

    assert model.gmp_is_stale is True
    assert model.status == "STALE"
    assert "STALE" in model.flags
    for row in model.rows:
        assert row.is_stale is True
        assert row.status == "STALE"
        assert "STALE" in row.flags


def test_3_10_t5_assumptions_list_printed_with_model():
    as_of = datetime(2026, 10, 19, 12, 0, tzinfo=timezone.utc)
    model = compute_funding_and_return_model(
        "TONBO-001",
        _tonbo_funding_input(),
        as_of=as_of,
    )

    keys = {item.key: item for item in model.assumptions}
    assert {
        "fd_placement_percent",
        "current_account_percent",
        "current_account_days",
        "annualisation_base_days",
        "annualised_return_capital_base",
        "days_basis",
    }.issubset(keys)
    assert all(item.requires_dcm_confirmation for item in model.assumptions)


def test_3_10_missing_dates_blocks_fd_line_only():
    as_of = datetime(2026, 10, 19, 12, 0, tzinfo=timezone.utc)
    model = compute_funding_and_return_model(
        "TONBO-001",
        _tonbo_funding_input(allotment_date=None),
        as_of=as_of,
    )

    assert model.days_blocked is None
    assert model.fd_placement_line.status == "BLOCKED"
    assert model.fd_placement_line.reason_code == "MISSING_DATES"
    assert model.current_account_line.status == "CALCULATED"


def test_3_10_rejects_allotment_before_closing():
    with pytest.raises(ValidationFailed):
        compute_funding_and_return_model(
            "TONBO-001",
            _tonbo_funding_input(
                closing_date=date(2026, 10, 22),
                allotment_date=date(2026, 10, 19),
            ),
        )


def test_3_10_rejects_float_rate():
    with pytest.raises(TypeError):
        FundingModelInput(fd_rate_percent=7.0)

