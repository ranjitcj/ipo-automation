
"""
Allotment, holding and stop-loss calculations for UC2.

All financial calculations use Decimal.
No floating-point arithmetic is permitted.

Functions:
    1. compute_allotment_and_holding()
    2. compute_max_shares_at_lot()
    3. compute_stop_loss()

Monetary conventions:
    - proposed_amount: INR crore
    - concentration_limit: INR crore
    - price: INR per share
    - allotted_shares: number of shares
    - holding_limit_percent: percentage points (e.g. Decimal("1"))
    - stop_loss_pct: fraction (e.g. Decimal("0.05"))
"""

from dataclasses import dataclass
from decimal import (
    Decimal,
    ROUND_DOWN,
    localcontext,
)

from app.core.exceptions import ValidationFailed
from app.core.units import normalize_unit


# ---------------------------------------------------------
# Constants
# ---------------------------------------------------------

ZERO = Decimal("0")
HUNDRED = Decimal("100")
INR_CRORE = "INR crore"
INR = "INR"


# ---------------------------------------------------------
# Output models
# ---------------------------------------------------------

@dataclass(frozen=True)
class AllotmentRow:
    """Allotment and holding results for one oversubscription case."""

    multiple: Decimal | None

    expected_allotment_amount: Decimal | None
    allotted_shares: int | None
    actual_allotment_value: Decimal | None

    holding_percent: Decimal | None

    concentration_headroom: Decimal | None
    holding_headroom_percent: Decimal | None

    status: str
    reason_code: str | None = None


@dataclass(frozen=True)
class Breakevens:
    """Minimum oversubscription multiples for policy thresholds."""

    concentration_multiple: Decimal | None
    holding_multiple: Decimal | None


@dataclass(frozen=True)
class StopLoss:
    """Stop-loss calculation for an acquisition price."""

    acquisition_price: Decimal
    stop_loss_pct: Decimal
    per_share: Decimal
    stop_price: Decimal


# ---------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------

def _require_decimal(value, name):
    """Validate a finite Decimal input."""

    if not isinstance(value, Decimal):
        raise TypeError(f"{name} must be Decimal")

    if not value.is_finite():
        raise ValidationFailed(
            f"{name} must be finite"
        )


def _require_positive_decimal(value, name):
    """Validate a strictly positive Decimal."""

    _require_decimal(value, name)

    if value <= ZERO:
        raise ValidationFailed(
            f"{name} must be greater than zero"
        )


def _require_non_negative_decimal(value, name):
    """Validate a non-negative Decimal."""

    _require_decimal(value, name)

    if value < ZERO:
        raise ValidationFailed(
            f"{name} cannot be negative"
        )


def _require_positive_integer(value, name):
    """Validate a strictly positive integer."""

    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value <= 0
    ):
        raise ValidationFailed(
            f"{name} must be a positive integer"
        )


# ---------------------------------------------------------
# Internal calculation helpers
# ---------------------------------------------------------

def _shares_for_amount(
    amount_inr_crore: Decimal,
    price: Decimal,
    lot_size: int,
) -> int:
    """
    Calculate maximum shares rounded down to a whole lot.

    Returns:
        Number of shares as an integer.
    """

    amount_inr = normalize_unit(
        amount_inr_crore,
        INR_CRORE,
        INR,
    )

    with localcontext() as ctx:
        ctx.prec = 28

        raw_shares = amount_inr / price

        lots = (
            raw_shares / Decimal(lot_size)
        ).to_integral_value(rounding=ROUND_DOWN)

        return int(lots) * lot_size


# ---------------------------------------------------------
# 3.7 compute_allotment_and_holding()
# ---------------------------------------------------------

def compute_allotment_and_holding(
    proposed_amount: Decimal,
    multiples: list[Decimal],
    price: Decimal,
    lot_size: int | None,
    post_issue_equity_shares: int,
    holding_limit_percent: Decimal,
    concentration_limit: Decimal,
) -> tuple[list[AllotmentRow], Breakevens]:
    """
    Calculate expected allotment and holding for each
    oversubscription multiple.

    Args:
        proposed_amount:
            Proposed application amount in INR crore.

        multiples:
            Expected oversubscription multiples.

        price:
            IPO issue price in INR per share.

        lot_size:
            Minimum tradable application lot.

        post_issue_equity_shares:
            Total post-issue equity shares.

        holding_limit_percent:
            Applicable holding threshold in percentage points.
            Example: Decimal("1") for 1%.

        concentration_limit:
            Application/allotment concentration threshold
            in INR crore.

    Returns:
        Tuple containing:
            - List of AllotmentRow
            - Breakevens

    Notes:
        - Expected allotment = proposed amount / multiple.
        - Shares are rounded down to a whole lot.
        - Actual allotment value uses rounded shares.
        - Holding denominator is post-issue equity shares.
        - Breakeven multiples are calculated independently.
        - Missing lot size or invalid multiples produce
          BLOCKED rows.
    """

    _require_positive_decimal(
        proposed_amount,
        "proposed_amount",
    )

    _require_positive_decimal(
        price,
        "price",
    )

    _require_positive_integer(
        post_issue_equity_shares,
        "post_issue_equity_shares",
    )

    _require_positive_decimal(
        holding_limit_percent,
        "holding_limit_percent",
    )

    if holding_limit_percent > HUNDRED:
        raise ValidationFailed(
            "holding_limit_percent cannot exceed 100"
        )

    _require_positive_decimal(
        concentration_limit,
        "concentration_limit",
    )

    if not isinstance(multiples, list):
        raise TypeError(
            "multiples must be a list"
        )

    for multiple in multiples:
        _require_decimal(
            multiple,
            "oversubscription multiple",
        )

    # -----------------------------------------------------
    # Breakeven calculations
    # -----------------------------------------------------

    # Minimum multiple for concentration threshold.
    concentration_multiple = (
        proposed_amount / concentration_limit
    )

    # Maximum shares allowed under holding threshold.
    allowed_holding_shares = (
        Decimal(post_issue_equity_shares)
        * holding_limit_percent
        / HUNDRED
    )

    # Monetary value of holding threshold in INR crore.
    holding_value = normalize_unit(
        allowed_holding_shares * price,
        INR,
        INR_CRORE,
    )

    holding_multiple = (
        proposed_amount / holding_value
    )

    breakevens = Breakevens(
        concentration_multiple=concentration_multiple,
        holding_multiple=holding_multiple,
    )

    # -----------------------------------------------------
    # Missing multiple handling
    # -----------------------------------------------------

    if not multiples:
        return [
            AllotmentRow(
                multiple=None,
                expected_allotment_amount=None,
                allotted_shares=None,
                actual_allotment_value=None,
                holding_percent=None,
                concentration_headroom=None,
                holding_headroom_percent=None,
                status="BLOCKED",
                reason_code="MISSING_MULTIPLE",
            )
        ], breakevens

    # -----------------------------------------------------
    # Allotment calculations
    # -----------------------------------------------------

    rows = []

    for multiple in multiples:

        # Invalid multiple: do not perform calculation.
        if multiple <= ZERO:

            rows.append(
                AllotmentRow(
                    multiple=multiple,
                    expected_allotment_amount=None,
                    allotted_shares=None,
                    actual_allotment_value=None,
                    holding_percent=None,
                    concentration_headroom=None,
                    holding_headroom_percent=None,
                    status="BLOCKED",
                    reason_code="INVALID_MULTIPLE",
                )
            )

            continue

        # Missing lot size blocks the calculation.
        if lot_size is None:

            rows.append(
                AllotmentRow(
                    multiple=multiple,
                    expected_allotment_amount=None,
                    allotted_shares=None,
                    actual_allotment_value=None,
                    holding_percent=None,
                    concentration_headroom=None,
                    holding_headroom_percent=None,
                    status="BLOCKED",
                    reason_code="MISSING_LOT_SIZE",
                )
            )

            continue

        _require_positive_integer(
            lot_size,
            "lot_size",
        )

        with localcontext() as ctx:
            ctx.prec = 28

            # Expected allotment amount in INR crore.
            expected_allotment = (
                proposed_amount / multiple
            )

            # Shares rounded down to a complete lot.
            allotted_shares = _shares_for_amount(
                expected_allotment,
                price,
                lot_size,
            )

            # Actual allotment value after lot rounding.
            actual_value = normalize_unit(
                Decimal(allotted_shares) * price,
                INR,
                INR_CRORE,
            )

            # Holding percentage.
            holding_percent = (
                Decimal(allotted_shares)
                / Decimal(post_issue_equity_shares)
                * HUNDRED
            )

            # Remaining concentration headroom.
            concentration_headroom = (
                concentration_limit - expected_allotment
            )

            # Remaining holding headroom in percentage points.
            holding_headroom = (
                holding_limit_percent - holding_percent
            )

        rows.append(
            AllotmentRow(
                multiple=multiple,
                expected_allotment_amount=expected_allotment,
                allotted_shares=allotted_shares,
                actual_allotment_value=actual_value,
                holding_percent=holding_percent,
                concentration_headroom=concentration_headroom,
                holding_headroom_percent=holding_headroom,
                status="CALCULATED",
                reason_code=None,
            )
        )

    return rows, breakevens


# ---------------------------------------------------------
# 3.8 compute_max_shares_at_lot()
# ---------------------------------------------------------

def compute_max_shares_at_lot(
    amount: Decimal,
    price: Decimal,
    lot: int,
) -> int:
    """
    Calculate maximum shares purchasable within an
    application amount, rounded down to a complete lot.

    Args:
        amount:
            Application amount in INR crore.

        price:
            Price per share in INR.

        lot:
            Lot size.

    Returns:
        Maximum whole-lot share quantity.

    Example:
        INR 595 crore at INR 700 with lot size 21.
    """

    _require_positive_decimal(
        amount,
        "amount",
    )

    _require_positive_decimal(
        price,
        "price",
    )

    _require_positive_integer(
        lot,
        "lot",
    )

    return _shares_for_amount(
        amount,
        price,
        lot,
    )


# ---------------------------------------------------------
# 3.9 compute_stop_loss()
# ---------------------------------------------------------

def compute_stop_loss(
    acquisition_price: Decimal,
    pct: Decimal,
) -> StopLoss:
    """
    Calculate stop-loss amount and stop price.

    Args:
        acquisition_price:
            Acquisition price in INR per share.

        pct:
            Stop-loss percentage expressed as a fraction.

            Example:
                Decimal("0.05") represents 5%.

    Returns:
        StopLoss containing:
            - Acquisition price
            - Stop-loss percentage
            - Stop-loss amount per share
            - Stop price

    Note:
        This is a reference calculation only.
        It does not monitor market prices or execute trades.
    """

    _require_positive_decimal(
        acquisition_price,
        "acquisition_price",
    )

    _require_positive_decimal(
        pct,
        "pct",
    )

    if pct >= Decimal("1"):
        raise ValidationFailed(
            "Stop-loss percentage must be less than 100%"
        )

    with localcontext() as ctx:
        ctx.prec = 28

        per_share = (
            acquisition_price * pct
        )

        stop_price = (
            acquisition_price - per_share
        )

    return StopLoss(
        acquisition_price=acquisition_price,
        stop_loss_pct=pct,
        per_share=per_share,
        stop_price=stop_price,
    )
