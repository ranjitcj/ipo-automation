
from decimal import Decimal

import pytest

from app.core.exceptions import ValidationFailed

from app.modules.calculation.allotment import (
    compute_allotment_and_holding,
    compute_max_shares_at_lot,
    compute_stop_loss,
)


# ---------------------------------------------------------
# Shared Tonbo reference inputs
# ---------------------------------------------------------

PROPOSED_AMOUNT = Decimal("595")
PRICE = Decimal("700")
LOT_SIZE = 21
POST_ISSUE_SHARES = 57282100

HOLDING_LIMIT = Decimal("1")
CONCENTRATION_LIMIT = Decimal("50")


# ---------------------------------------------------------
# 3.7 compute_allotment_and_holding()
# ---------------------------------------------------------

def test_3_7_t1_allotment_at_25x():
    rows, breakevens = compute_allotment_and_holding(
        proposed_amount=PROPOSED_AMOUNT,
        multiples=[Decimal("25")],
        price=PRICE,
        lot_size=LOT_SIZE,
        post_issue_equity_shares=POST_ISSUE_SHARES,
        holding_limit_percent=HOLDING_LIMIT,
        concentration_limit=CONCENTRATION_LIMIT,
    )

    row = rows[0]

    assert row.expected_allotment_amount == Decimal("23.8")
    assert row.allotted_shares == 339990

    assert abs(
        row.holding_percent - Decimal("0.5935")
    ) < Decimal("0.0001")

    assert row.status == "CALCULATED"
    assert row.reason_code is None


def test_3_7_t2_allotment_at_50x():
    rows, _ = compute_allotment_and_holding(
        PROPOSED_AMOUNT,
        [Decimal("50")],
        PRICE,
        LOT_SIZE,
        POST_ISSUE_SHARES,
        HOLDING_LIMIT,
        CONCENTRATION_LIMIT,
    )

    assert rows[0].expected_allotment_amount == Decimal("11.9")


def test_3_7_t3_concentration_boundary_at_11_9x():
    rows, _ = compute_allotment_and_holding(
        PROPOSED_AMOUNT,
        [Decimal("11.9")],
        PRICE,
        LOT_SIZE,
        POST_ISSUE_SHARES,
        HOLDING_LIMIT,
        CONCENTRATION_LIMIT,
    )

    row = rows[0]

    assert row.expected_allotment_amount == Decimal("50")
    assert row.concentration_headroom == Decimal("0")


def test_3_7_t4_holding_boundary_at_14x_and_15x():
    rows, _ = compute_allotment_and_holding(
        PROPOSED_AMOUNT,
        [Decimal("14"), Decimal("15")],
        PRICE,
        LOT_SIZE,
        POST_ISSUE_SHARES,
        HOLDING_LIMIT,
        CONCENTRATION_LIMIT,
    )

    row_14x = rows[0]
    row_15x = rows[1]

    assert row_14x.allotted_shares == 607131
    assert row_15x.allotted_shares == 566664

    assert row_14x.holding_percent > HOLDING_LIMIT
    assert row_15x.holding_percent < HOLDING_LIMIT


def test_3_7_t5_breakeven_multiples():
    _, breakevens = compute_allotment_and_holding(
        PROPOSED_AMOUNT,
        [Decimal("25")],
        PRICE,
        LOT_SIZE,
        POST_ISSUE_SHARES,
        HOLDING_LIMIT,
        CONCENTRATION_LIMIT,
    )

    assert breakevens.concentration_multiple == Decimal("11.9")

    assert abs(
        breakevens.holding_multiple - Decimal("14.84")
    ) < Decimal("0.01")


def test_3_7_t6_missing_multiple_returns_blocked():
    rows, _ = compute_allotment_and_holding(
        PROPOSED_AMOUNT,
        [],
        PRICE,
        LOT_SIZE,
        POST_ISSUE_SHARES,
        HOLDING_LIMIT,
        CONCENTRATION_LIMIT,
    )

    assert len(rows) == 1
    assert rows[0].status == "BLOCKED"
    assert rows[0].reason_code == "MISSING_MULTIPLE"


def test_3_7_invalid_multiple_returns_blocked():
    rows, _ = compute_allotment_and_holding(
        PROPOSED_AMOUNT,
        [Decimal("0")],
        PRICE,
        LOT_SIZE,
        POST_ISSUE_SHARES,
        HOLDING_LIMIT,
        CONCENTRATION_LIMIT,
    )

    assert rows[0].status == "BLOCKED"
    assert rows[0].reason_code == "INVALID_MULTIPLE"


def test_3_7_missing_lot_size_returns_blocked():
    rows, _ = compute_allotment_and_holding(
        PROPOSED_AMOUNT,
        [Decimal("25")],
        PRICE,
        None,
        POST_ISSUE_SHARES,
        HOLDING_LIMIT,
        CONCENTRATION_LIMIT,
    )

    assert rows[0].status == "BLOCKED"
    assert rows[0].reason_code == "MISSING_LOT_SIZE"


def test_3_7_float_input_rejected():
    with pytest.raises(TypeError):
        compute_allotment_and_holding(
            595.0,
            [Decimal("25")],
            PRICE,
            LOT_SIZE,
            POST_ISSUE_SHARES,
            HOLDING_LIMIT,
            CONCENTRATION_LIMIT,
        )


def test_3_7_invalid_price_rejected():
    with pytest.raises(ValidationFailed):
        compute_allotment_and_holding(
            PROPOSED_AMOUNT,
            [Decimal("25")],
            Decimal("0"),
            LOT_SIZE,
            POST_ISSUE_SHARES,
            HOLDING_LIMIT,
            CONCENTRATION_LIMIT,
        )


# ---------------------------------------------------------
# 3.8 compute_max_shares_at_lot()
# ---------------------------------------------------------

def test_3_8_t1_max_shares_at_700():
    result = compute_max_shares_at_lot(
        Decimal("595"),
        Decimal("700"),
        21,
    )

    assert result == 8499981


def test_3_8_t2_max_shares_at_665():
    result = compute_max_shares_at_lot(
        Decimal("595"),
        Decimal("665"),
        21,
    )

    assert result == 8947365


def test_3_8_t3_amount_below_one_lot():
    result = compute_max_shares_at_lot(
        Decimal("0.001"),
        Decimal("700"),
        21,
    )

    assert result == 0


def test_3_8_t4_zero_lot_rejected():
    with pytest.raises(ValidationFailed):
        compute_max_shares_at_lot(
            Decimal("595"),
            Decimal("700"),
            0,
        )


def test_3_8_quantity_never_exceeds_amount():
    amount = Decimal("595")
    price = Decimal("700")

    shares = compute_max_shares_at_lot(
        amount,
        price,
        21,
    )

    amount_inr = amount * Decimal("10000000")

    assert Decimal(shares) * price <= amount_inr
    assert shares % 21 == 0


# ---------------------------------------------------------
# 3.9 compute_stop_loss()
# ---------------------------------------------------------

def test_3_9_t1_stop_loss_at_700():
    result = compute_stop_loss(
        Decimal("700"),
        Decimal("0.05"),
    )

    assert result.per_share == Decimal("35.00")
    assert result.stop_price == Decimal("665.00")


def test_3_9_t2_stop_loss_at_665():
    result = compute_stop_loss(
        Decimal("665"),
        Decimal("0.05"),
    )

    assert result.per_share == Decimal("33.25")
    assert result.stop_price == Decimal("631.75")


def test_3_9_t3_zero_acquisition_price_rejected():
    with pytest.raises(ValidationFailed):
        compute_stop_loss(
            Decimal("0"),
            Decimal("0.05"),
        )


def test_3_9_float_input_rejected():
    with pytest.raises(TypeError):
        compute_stop_loss(
            700.0,
            Decimal("0.05"),
        )


def test_3_9_stop_loss_cannot_equal_100_percent():
    with pytest.raises(ValidationFailed):
        compute_stop_loss(
            Decimal("700"),
            Decimal("1"),
        )
