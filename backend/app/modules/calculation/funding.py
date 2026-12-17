
"""
IPO funding calculations for UC2.

Responsibilities:
- Calculate capital required for an IPO application.
- Calculate affordable whole lots.
- Calculate remaining funding balance.
- Identify funding shortfalls.
- Produce a consolidated funding plan.

All monetary values use Decimal.

Monetary conventions:
    - available_amount: INR crore
    - required_amount: INR crore
    - price: INR per share
    - lot_size: shares per lot
    - shares: number of shares
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import (
    Decimal,
    ROUND_DOWN,
    localcontext,
)
from typing import Protocol, runtime_checkable

from app.core.clock import utc_now
from app.core.exceptions import ValidationFailed
from app.core.units import normalize_unit
from app.modules.calculation.allotment import (
    Breakevens,
    compute_allotment_and_holding,
)
from app.modules.calculation.constants import CALCULATION_PRECISION


# ---------------------------------------------------------
# Constants
# ---------------------------------------------------------

ZERO = Decimal("0")
HUNDRED = Decimal("100")
INR = "INR"
INR_CRORE = "INR crore"
DEFAULT_DAYS_BASIS = 365
DEFAULT_CURRENT_ACCOUNT_DAYS = 2
DEFAULT_SNAPSHOT_MAX_AGE_HOURS = 24
DEFAULT_HOLDING_LIMIT_PERCENT = Decimal("1")
DEFAULT_CONCENTRATION_LIMIT = Decimal("50")
UNOFFICIAL_GMP_LABEL = "UNOFFICIAL"
CAPITAL_BASE_PROPOSED = "PROPOSED_AMOUNT"
CAPITAL_BASE_ALLOTTED = "ALLOTTED_AMOUNT"
ALLOWED_CAPITAL_BASES = {
    CAPITAL_BASE_PROPOSED,
    CAPITAL_BASE_ALLOTTED,
}


# ---------------------------------------------------------
# Output model
# ---------------------------------------------------------

@dataclass(frozen=True)
class FundingPlan:
    """Consolidated funding calculation for an IPO application."""

    available_amount: Decimal
    requested_lots: int
    lot_size: int
    price: Decimal

    requested_shares: int
    affordable_lots: int
    affordable_shares: int

    required_amount: Decimal
    affordable_amount: Decimal

    balance: Decimal
    shortfall: Decimal

    status: str
    reason_code: str | None = None


# ---------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------

def _require_decimal(value, name):
    """Require a finite Decimal value."""

    if not isinstance(value, Decimal):
        raise TypeError(f"{name} must be Decimal")

    if not value.is_finite():
        raise ValidationFailed(
            f"{name} must be finite"
        )


def _require_positive_decimal(value, name):
    """Require a strictly positive Decimal."""

    _require_decimal(value, name)

    if value <= ZERO:
        raise ValidationFailed(
            f"{name} must be greater than zero"
        )


def _require_non_negative_decimal(value, name):
    """Require a non-negative Decimal."""

    _require_decimal(value, name)

    if value < ZERO:
        raise ValidationFailed(
            f"{name} cannot be negative"
        )


def _require_positive_integer(value, name):
    """Require a strictly positive integer."""

    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value <= 0
    ):
        raise ValidationFailed(
            f"{name} must be a positive integer"
        )


# ---------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------

def _amount_for_shares(
    shares: int,
    price: Decimal,
) -> Decimal:
    """
    Calculate monetary value of shares in INR crore.
    """

    with localcontext() as context:
        context.prec = 28

        amount_inr = Decimal(shares) * price

        return normalize_unit(
            amount_inr,
            INR,
            INR_CRORE,
        )


# ---------------------------------------------------------
# 1. Compute funding requirement
# ---------------------------------------------------------

def compute_funding_requirement(
    lots: int,
    lot_size: int,
    price: Decimal,
) -> Decimal:
    """
    Calculate total capital required for an IPO application.

    Args:
        lots: Number of application lots.
        lot_size: Shares per lot.
        price: Issue price per share in INR.

    Returns:
        Required capital in INR crore.
    """

    _require_positive_integer(lots, "lots")
    _require_positive_integer(lot_size, "lot_size")
    _require_positive_decimal(price, "price")

    shares = lots * lot_size

    return _amount_for_shares(
        shares,
        price,
    )


# ---------------------------------------------------------
# 2. Compute affordable lots
# ---------------------------------------------------------

def compute_affordable_lots(
    available_amount: Decimal,
    price: Decimal,
    lot_size: int,
) -> int:
    """
    Calculate maximum whole IPO lots affordable.

    Args:
        available_amount: Available capital in INR crore.
        price: Issue price per share in INR.
        lot_size: Shares per lot.

    Returns:
        Maximum affordable whole lots.

    Partial lots are never permitted.
    """

    _require_non_negative_decimal(
        available_amount,
        "available_amount",
    )

    _require_positive_decimal(price, "price")
    _require_positive_integer(lot_size, "lot_size")

    if available_amount == ZERO:
        return 0

    available_inr = normalize_unit(
        available_amount,
        INR_CRORE,
        INR,
    )

    with localcontext() as context:
        context.prec = 28

        lot_cost = Decimal(lot_size) * price

        affordable = (
            available_inr / lot_cost
        ).to_integral_value(
            rounding=ROUND_DOWN
        )

        return int(affordable)


# ---------------------------------------------------------
# 3. Compute funding balance
# ---------------------------------------------------------

def compute_funding_balance(
    available_amount: Decimal,
    required_amount: Decimal,
) -> tuple[Decimal, Decimal]:
    """
    Calculate remaining balance and funding shortfall.

    Args:
        available_amount: Available capital in INR crore.
        required_amount: Required capital in INR crore.

    Returns:
        Tuple containing:
            - Balance (zero when insufficient).
            - Shortfall (zero when sufficiently funded).
    """

    _require_non_negative_decimal(
        available_amount,
        "available_amount",
    )

    _require_non_negative_decimal(
        required_amount,
        "required_amount",
    )

    with localcontext() as context:
        context.prec = 28

        difference = (
            available_amount - required_amount
        )

        balance = max(difference, ZERO)
        shortfall = max(-difference, ZERO)

    return balance, shortfall


# ---------------------------------------------------------
# 4. Compute consolidated funding plan
# ---------------------------------------------------------

def compute_funding_plan(
    available_amount: Decimal,
    requested_lots: int,
    lot_size: int,
    price: Decimal,
) -> FundingPlan:
    """
    Produce a consolidated IPO funding plan.

    Returns:
        FundingPlan with:
            - Available capital.
            - Requested lots and shares.
            - Affordable lots and shares.
            - Required capital.
            - Affordable capital utilisation.
            - Remaining balance.
            - Funding shortfall.
            - Funding status.

    Status:
        FUNDED:
            Available capital covers the requested application.

        INSUFFICIENT_FUNDS:
            Available capital does not cover the requested
            application.
    """

    _require_non_negative_decimal(
        available_amount,
        "available_amount",
    )

    _require_positive_integer(
        requested_lots,
        "requested_lots",
    )

    _require_positive_integer(
        lot_size,
        "lot_size",
    )

    _require_positive_decimal(
        price,
        "price",
    )

    requested_shares = requested_lots * lot_size

    required_amount = compute_funding_requirement(
        lots=requested_lots,
        lot_size=lot_size,
        price=price,
    )

    affordable_lots = compute_affordable_lots(
        available_amount=available_amount,
        price=price,
        lot_size=lot_size,
    )

    affordable_shares = affordable_lots * lot_size

    affordable_amount = _amount_for_shares(
        affordable_shares,
        price,
    )

    balance, shortfall = compute_funding_balance(
        available_amount=available_amount,
        required_amount=required_amount,
    )

    funded = affordable_lots >= requested_lots

    return FundingPlan(
        available_amount=available_amount,
        requested_lots=requested_lots,
        lot_size=lot_size,
        price=price,
        requested_shares=requested_shares,
        affordable_lots=affordable_lots,
        affordable_shares=affordable_shares,
        required_amount=required_amount,
        affordable_amount=affordable_amount,
        balance=balance,
        shortfall=shortfall,
        status=(
            "FUNDED"
            if funded
            else "INSUFFICIENT_FUNDS"
        ),
        reason_code=(
            None
            if funded
            else "INSUFFICIENT_FUNDS"
        ),
    )


# ---------------------------------------------------------
# 3.10 Funding and return model
# ---------------------------------------------------------

@dataclass(frozen=True)
class FundingAssumption:
    """Explicit assumption printed with the funding model for DCM review."""

    key: str
    value: Decimal | int | str
    unit: str
    description: str
    requires_dcm_confirmation: bool = True


@dataclass(frozen=True)
class FundingAssumptions:
    """
    Configurable assumptions for broken (#REF!) reference cells.

    Split percentages, the 2-day current-account period, and the
    annualisation base are kept configurable and flagged for DCM
    confirmation on Reviewer_Inputs.
    """

    fd_placement_percent: Decimal | None = None
    current_account_percent: Decimal | None = None
    current_account_days: int | None = DEFAULT_CURRENT_ACCOUNT_DAYS
    annualisation_base_days: int = DEFAULT_DAYS_BASIS
    annualised_return_capital_base: str = CAPITAL_BASE_PROPOSED
    days_basis: int = DEFAULT_DAYS_BASIS
    needs_dcm_confirmation: bool = True

    def __post_init__(self):
        for field_name in (
            "fd_placement_percent",
            "current_account_percent",
        ):
            val = getattr(self, field_name)
            if val is not None:
                _require_non_negative_decimal(val, field_name)
                if val > HUNDRED:
                    raise ValidationFailed(
                        f"{field_name} cannot exceed 100"
                    )

        if self.current_account_days is not None:
            if (
                isinstance(self.current_account_days, bool)
                or not isinstance(self.current_account_days, int)
                or self.current_account_days < 0
            ):
                raise ValidationFailed(
                    "current_account_days must be a non-negative integer"
                )

        _require_positive_integer(
            self.annualisation_base_days,
            "annualisation_base_days",
        )
        _require_positive_integer(self.days_basis, "days_basis")

        if self.annualised_return_capital_base not in ALLOWED_CAPITAL_BASES:
            raise ValidationFailed(
                "Unsupported annualised_return_capital_base: "
                f"{self.annualised_return_capital_base!r}"
            )

        if not isinstance(self.needs_dcm_confirmation, bool):
            raise TypeError("needs_dcm_confirmation must be bool")

    def to_items(self) -> tuple[FundingAssumption, ...]:
        """Return printable assumption items flagged for DCM confirmation."""

        return (
            FundingAssumption(
                key="fd_placement_percent",
                value=(
                    self.fd_placement_percent
                    if self.fd_placement_percent is not None
                    else "UNCONFIRMED"
                ),
                unit="percent",
                description=(
                    "Share of application amount placed in FD "
                    "(reference cell #REF! - DCM confirmation required)"
                ),
                requires_dcm_confirmation=self.needs_dcm_confirmation,
            ),
            FundingAssumption(
                key="current_account_percent",
                value=(
                    self.current_account_percent
                    if self.current_account_percent is not None
                    else "UNCONFIRMED"
                ),
                unit="percent",
                description=(
                    "Share of application amount funded via current account "
                    "(reference cell #REF! - DCM confirmation required)"
                ),
                requires_dcm_confirmation=self.needs_dcm_confirmation,
            ),
            FundingAssumption(
                key="current_account_days",
                value=(
                    self.current_account_days
                    if self.current_account_days is not None
                    else "UNCONFIRMED"
                ),
                unit="days",
                description=(
                    "Current-account funding duration in days "
                    "(reference cell #REF! - DCM confirmation required)"
                ),
                requires_dcm_confirmation=self.needs_dcm_confirmation,
            ),
            FundingAssumption(
                key="annualisation_base_days",
                value=self.annualisation_base_days,
                unit="days",
                description=(
                    "Day-count base used to annualise net return "
                    "(DCM confirmation required)"
                ),
                requires_dcm_confirmation=self.needs_dcm_confirmation,
            ),
            FundingAssumption(
                key="annualised_return_capital_base",
                value=self.annualised_return_capital_base,
                unit="basis",
                description=(
                    "Capital denominator used for annualised return % "
                    "(DCM confirmation required)"
                ),
                requires_dcm_confirmation=self.needs_dcm_confirmation,
            ),
            FundingAssumption(
                key="days_basis",
                value=self.days_basis,
                unit="days",
                description="Annual day-count convention for funding cost",
                requires_dcm_confirmation=self.needs_dcm_confirmation,
            ),
        )


@dataclass(frozen=True)
class FundingModelInput:
    """Validated and reviewer-supplied inputs for the funding and return model."""

    proposed_amount: Decimal | None = None
    multiples: list[Decimal] | None = None
    price: Decimal | None = None
    lot_size: int | None = None
    post_issue_equity_shares: int | None = None

    closing_date: date | None = None
    allotment_date: date | None = None

    fd_rate_percent: Decimal | None = None
    treps_rate_percent: Decimal | None = None

    gmp_per_share: Decimal | None = None
    gmp_timestamp: datetime | None = None
    gmp_is_stale: bool | None = None

    holding_limit_percent: Decimal = DEFAULT_HOLDING_LIMIT_PERCENT
    concentration_limit: Decimal = DEFAULT_CONCENTRATION_LIMIT
    assumptions: FundingAssumptions = FundingAssumptions()
    snapshot_max_age_hours: int = DEFAULT_SNAPSHOT_MAX_AGE_HOURS

    def __post_init__(self):
        if self.proposed_amount is not None:
            _require_positive_decimal(
                self.proposed_amount, "proposed_amount"
            )

        if self.price is not None:
            _require_positive_decimal(self.price, "price")

        if self.lot_size is not None:
            _require_positive_integer(self.lot_size, "lot_size")

        if self.post_issue_equity_shares is not None:
            _require_positive_integer(
                self.post_issue_equity_shares,
                "post_issue_equity_shares",
            )

        if self.multiples is not None:
            if not isinstance(self.multiples, list):
                raise TypeError("multiples must be a list")
            for multiple in self.multiples:
                _require_decimal(multiple, "oversubscription multiple")

        for rate_name in ("fd_rate_percent", "treps_rate_percent"):
            rate = getattr(self, rate_name)
            if rate is not None:
                _require_non_negative_decimal(rate, rate_name)

        if self.gmp_per_share is not None:
            _require_decimal(self.gmp_per_share, "gmp_per_share")

        if self.gmp_timestamp is not None:
            if not isinstance(self.gmp_timestamp, datetime):
                raise TypeError("gmp_timestamp must be datetime")
            if (
                self.gmp_timestamp.tzinfo is None
                or self.gmp_timestamp.utcoffset() is None
            ):
                raise ValidationFailed(
                    "gmp_timestamp must be timezone-aware"
                )

        if (
            self.closing_date is not None
            and not isinstance(self.closing_date, date)
        ):
            raise TypeError("closing_date must be date")

        if (
            self.allotment_date is not None
            and not isinstance(self.allotment_date, date)
        ):
            raise TypeError("allotment_date must be date")

        _require_positive_decimal(
            self.holding_limit_percent, "holding_limit_percent"
        )
        _require_positive_decimal(
            self.concentration_limit, "concentration_limit"
        )

        if not isinstance(self.assumptions, FundingAssumptions):
            raise TypeError(
                "assumptions must be FundingAssumptions"
            )

        _require_positive_integer(
            self.snapshot_max_age_hours, "snapshot_max_age_hours"
        )


@runtime_checkable
class FundingInputReader(Protocol):
    """Repository/reader protocol for funding and return model inputs."""

    def get_funding_inputs(self, case_id: str) -> FundingModelInput:
        """Return reviewer and market inputs for the requested IPO case."""
        ...


@dataclass(frozen=True)
class FundingCostLine:
    """One line of the funding cost calculation (FD placement or current account)."""

    line_name: str
    cost_amount: Decimal | None
    percent_allocation: Decimal | None
    rate_percent: Decimal | None
    days: int | None
    status: str
    reason_code: str | None = None


@dataclass(frozen=True)
class FundingReturnRow:
    """Pro-rata allotment, funding cost, and return summary for one multiple."""

    multiple: Decimal | None
    pro_rata_shares: int | None
    pro_rata_amount: Decimal | None
    expected_allotment_amount: Decimal | None

    fd_placement_cost: Decimal | None
    current_account_cost: Decimal | None
    total_cost: Decimal | None

    gmp_per_share: Decimal | None
    gmp_label: str
    gmp_timestamp: datetime | None
    is_stale: bool

    expected_return: Decimal | None
    net_return: Decimal | None
    annualised_return_percent: Decimal | None

    status: str
    reason_code: str | None = None
    flags: tuple[str, ...] = ()


@dataclass(frozen=True)
class FundingModel:
    """Consolidated funding cost and expected return model for an IPO case."""

    case_id: str
    days_blocked: int | None
    fd_placement_line: FundingCostLine
    current_account_line: FundingCostLine
    total_cost_of_funds: Decimal | None
    rows: tuple[FundingReturnRow, ...]
    assumptions: tuple[FundingAssumption, ...]
    assumptions_config: FundingAssumptions
    breakevens: Breakevens | None = None
    gmp_label: str = UNOFFICIAL_GMP_LABEL
    gmp_timestamp: datetime | None = None
    gmp_is_stale: bool = False
    status: str = "CALCULATED"
    flags: tuple[str, ...] = ()


def _compute_days_blocked(
    closing_date: date | None,
    allotment_date: date | None,
) -> tuple[int | None, str | None]:
    """Compute days blocked from closing date to allotment date."""

    if closing_date is None or allotment_date is None:
        return None, "MISSING_DATES"

    days = (allotment_date - closing_date).days
    if days < 0:
        raise ValidationFailed(
            "allotment_date cannot precede closing_date"
        )

    return days, None


def _compute_cost_line(
    line_name: str,
    percent_allocation: Decimal | None,
    proposed_amount: Decimal | None,
    rate_percent: Decimal | None,
    days: int | None,
    days_basis: int,
    missing_rate_reason: str,
    missing_days_reason: str,
) -> FundingCostLine:
    """Compute a single funding cost line or return a BLOCKED line."""

    if proposed_amount is None:
        return FundingCostLine(
            line_name=line_name,
            cost_amount=None,
            percent_allocation=percent_allocation,
            rate_percent=rate_percent,
            days=days,
            status="BLOCKED",
            reason_code="MISSING_PROPOSED_AMOUNT",
        )

    if percent_allocation is None:
        return FundingCostLine(
            line_name=line_name,
            cost_amount=None,
            percent_allocation=None,
            rate_percent=rate_percent,
            days=days,
            status="BLOCKED",
            reason_code="MISSING_ASSUMPTION",
        )

    if rate_percent is None:
        return FundingCostLine(
            line_name=line_name,
            cost_amount=None,
            percent_allocation=percent_allocation,
            rate_percent=None,
            days=days,
            status="BLOCKED",
            reason_code=missing_rate_reason,
        )

    if days is None:
        return FundingCostLine(
            line_name=line_name,
            cost_amount=None,
            percent_allocation=percent_allocation,
            rate_percent=rate_percent,
            days=None,
            status="BLOCKED",
            reason_code=missing_days_reason,
        )

    with localcontext() as ctx:
        ctx.prec = CALCULATION_PRECISION
        cost = (
            (percent_allocation / HUNDRED)
            * proposed_amount
            * (rate_percent / HUNDRED)
            * Decimal(days)
            / Decimal(days_basis)
        )

    return FundingCostLine(
        line_name=line_name,
        cost_amount=cost,
        percent_allocation=percent_allocation,
        rate_percent=rate_percent,
        days=days,
        status="CALCULATED",
        reason_code=None,
    )


def _is_gmp_stale(
    data: FundingModelInput,
    reference_time: datetime,
) -> bool:
    """Determine whether the GMP snapshot is stale."""

    if data.gmp_is_stale is True:
        return True

    if data.gmp_per_share is None:
        return False

    if data.gmp_timestamp is None:
        return True

    age = reference_time - data.gmp_timestamp
    return age > timedelta(hours=data.snapshot_max_age_hours)


def compute_funding_and_return_model(
    case_id: str,
    funding_input: FundingModelInput | FundingInputReader,
    as_of: datetime | None = None,
) -> FundingModel:
    """
    Reproduce the reference working's funding cost and return model.

    Formulas (all Decimal):
        days_blocked = allotment_date - closing_date
        fd_placement_cost = (fd_pct / 100) * amount * (fd_rate / 100) * days_blocked / 365
        current_account_cost = (ca_pct / 100) * amount * (treps_rate / 100) * ca_days / 365
        total_cost_of_funds = fd_placement_cost + current_account_cost
        expected_return = allotted_shares * gmp_per_share (converted to INR crore)
        net_return = expected_return - total_cost_of_funds
        annualised_return_percent = (net_return / capital_base) * (annualisation_base / days_blocked) * 100

    Any missing input blocks only the affected line(s).
    A stale GMP snapshot flags rows as STALE.
    """

    if not isinstance(case_id, str) or not case_id.strip():
        raise ValueError("case_id cannot be empty")

    if isinstance(funding_input, FundingInputReader):
        data = funding_input.get_funding_inputs(case_id)
    elif isinstance(funding_input, FundingModelInput):
        data = funding_input
    else:
        raise TypeError(
            "funding_input must be FundingModelInput or FundingInputReader"
        )

    if not isinstance(data, FundingModelInput):
        raise TypeError(
            "FundingInputReader must return FundingModelInput"
        )

    if as_of is None:
        reference_time = utc_now()
    else:
        if not isinstance(as_of, datetime):
            raise TypeError("as_of must be datetime")
        if as_of.tzinfo is None or as_of.utcoffset() is None:
            raise ValidationFailed("as_of must be timezone-aware")
        reference_time = as_of

    assumptions_cfg = data.assumptions
    printable_assumptions = assumptions_cfg.to_items()

    days_blocked, days_reason = _compute_days_blocked(
        data.closing_date,
        data.allotment_date,
    )

    fd_line = _compute_cost_line(
        line_name="FD_PLACEMENT",
        percent_allocation=assumptions_cfg.fd_placement_percent,
        proposed_amount=data.proposed_amount,
        rate_percent=data.fd_rate_percent,
        days=days_blocked,
        days_basis=assumptions_cfg.days_basis,
        missing_rate_reason="MISSING_FD_RATE",
        missing_days_reason=days_reason or "MISSING_DATES",
    )

    ca_line = _compute_cost_line(
        line_name="CURRENT_ACCOUNT",
        percent_allocation=assumptions_cfg.current_account_percent,
        proposed_amount=data.proposed_amount,
        rate_percent=data.treps_rate_percent,
        days=assumptions_cfg.current_account_days,
        days_basis=assumptions_cfg.days_basis,
        missing_rate_reason="MISSING_TREPS_RATE",
        missing_days_reason="MISSING_ASSUMPTION",
    )

    if fd_line.status == "CALCULATED" and ca_line.status == "CALCULATED":
        total_cost: Decimal | None = (
            fd_line.cost_amount + ca_line.cost_amount
        )
        cost_block_reason: str | None = None
    else:
        total_cost = None
        cost_block_reason = (
            ca_line.reason_code
            if ca_line.status == "BLOCKED"
            else fd_line.reason_code
        )

    gmp_stale = _is_gmp_stale(data, reference_time)

    # Check prerequisites for compute_allotment_and_holding.
    allotment_missing_reason: str | None = None
    if data.proposed_amount is None:
        allotment_missing_reason = "MISSING_PROPOSED_AMOUNT"
    elif data.price is None:
        allotment_missing_reason = "MISSING_PRICE"
    elif data.post_issue_equity_shares is None:
        allotment_missing_reason = "MISSING_POST_ISSUE_SHARES"
    elif data.multiples is None:
        allotment_missing_reason = "MISSING_MULTIPLE"

    breakevens: Breakevens | None = None
    rows: list[FundingReturnRow] = []

    if allotment_missing_reason is not None:
        target_multiples = data.multiples if data.multiples else [None]
        for mult in target_multiples:
            rows.append(
                FundingReturnRow(
                    multiple=mult,
                    pro_rata_shares=None,
                    pro_rata_amount=None,
                    expected_allotment_amount=None,
                    fd_placement_cost=fd_line.cost_amount,
                    current_account_cost=ca_line.cost_amount,
                    total_cost=total_cost,
                    gmp_per_share=data.gmp_per_share,
                    gmp_label=UNOFFICIAL_GMP_LABEL,
                    gmp_timestamp=data.gmp_timestamp,
                    is_stale=gmp_stale,
                    expected_return=None,
                    net_return=None,
                    annualised_return_percent=None,
                    status="BLOCKED",
                    reason_code=allotment_missing_reason,
                    flags=("STALE",) if gmp_stale else (),
                )
            )
    else:
        allotment_rows, breakevens = compute_allotment_and_holding(
            proposed_amount=data.proposed_amount,
            multiples=data.multiples,
            price=data.price,
            lot_size=data.lot_size,
            post_issue_equity_shares=data.post_issue_equity_shares,
            holding_limit_percent=data.holding_limit_percent,
            concentration_limit=data.concentration_limit,
        )

        for allotment_row in allotment_rows:
            if allotment_row.status == "BLOCKED":
                rows.append(
                    FundingReturnRow(
                        multiple=allotment_row.multiple,
                        pro_rata_shares=None,
                        pro_rata_amount=None,
                        expected_allotment_amount=None,
                        fd_placement_cost=fd_line.cost_amount,
                        current_account_cost=ca_line.cost_amount,
                        total_cost=total_cost,
                        gmp_per_share=data.gmp_per_share,
                        gmp_label=UNOFFICIAL_GMP_LABEL,
                        gmp_timestamp=data.gmp_timestamp,
                        is_stale=gmp_stale,
                        expected_return=None,
                        net_return=None,
                        annualised_return_percent=None,
                        status="BLOCKED",
                        reason_code=allotment_row.reason_code,
                        flags=("STALE",) if gmp_stale else (),
                    )
                )
                continue

            if data.gmp_per_share is None:
                rows.append(
                    FundingReturnRow(
                        multiple=allotment_row.multiple,
                        pro_rata_shares=allotment_row.allotted_shares,
                        pro_rata_amount=allotment_row.actual_allotment_value,
                        expected_allotment_amount=(
                            allotment_row.expected_allotment_amount
                        ),
                        fd_placement_cost=fd_line.cost_amount,
                        current_account_cost=ca_line.cost_amount,
                        total_cost=total_cost,
                        gmp_per_share=None,
                        gmp_label=UNOFFICIAL_GMP_LABEL,
                        gmp_timestamp=data.gmp_timestamp,
                        is_stale=False,
                        expected_return=None,
                        net_return=None,
                        annualised_return_percent=None,
                        status="BLOCKED",
                        reason_code="MISSING_GMP",
                        flags=(),
                    )
                )
                continue

            with localcontext() as ctx:
                ctx.prec = CALCULATION_PRECISION
                expected_return_inr = (
                    Decimal(allotment_row.allotted_shares)
                    * data.gmp_per_share
                )
                expected_return = normalize_unit(
                    expected_return_inr,
                    INR,
                    INR_CRORE,
                )

            if total_cost is None:
                rows.append(
                    FundingReturnRow(
                        multiple=allotment_row.multiple,
                        pro_rata_shares=allotment_row.allotted_shares,
                        pro_rata_amount=allotment_row.actual_allotment_value,
                        expected_allotment_amount=(
                            allotment_row.expected_allotment_amount
                        ),
                        fd_placement_cost=fd_line.cost_amount,
                        current_account_cost=ca_line.cost_amount,
                        total_cost=None,
                        gmp_per_share=data.gmp_per_share,
                        gmp_label=UNOFFICIAL_GMP_LABEL,
                        gmp_timestamp=data.gmp_timestamp,
                        is_stale=gmp_stale,
                        expected_return=expected_return,
                        net_return=None,
                        annualised_return_percent=None,
                        status="BLOCKED",
                        reason_code=cost_block_reason,
                        flags=("STALE",) if gmp_stale else (),
                    )
                )
                continue

            with localcontext() as ctx:
                ctx.prec = CALCULATION_PRECISION
                net_return = expected_return - total_cost

                if (
                    assumptions_cfg.annualised_return_capital_base
                    == CAPITAL_BASE_ALLOTTED
                ):
                    capital_base = allotment_row.actual_allotment_value
                else:
                    capital_base = data.proposed_amount

                annualised_pct: Decimal | None = None
                row_block_reason: str | None = None

                if days_blocked is None:
                    row_block_reason = days_reason or "MISSING_DATES"
                elif days_blocked == 0:
                    row_block_reason = "ZERO_DAYS_BLOCKED"
                elif capital_base is None or capital_base <= ZERO:
                    row_block_reason = "ZERO_CAPITAL_BASE"
                else:
                    annualised_pct = (
                        (net_return / capital_base)
                        * (
                            Decimal(assumptions_cfg.annualisation_base_days)
                            / Decimal(days_blocked)
                        )
                        * HUNDRED
                    )

            if row_block_reason is not None:
                row_status = "BLOCKED"
                row_reason = row_block_reason
                row_flags = ("STALE",) if gmp_stale else ()
            elif gmp_stale:
                row_status = "STALE"
                row_reason = "STALE_GMP"
                row_flags = ("STALE",)
            else:
                row_status = "CALCULATED"
                row_reason = None
                row_flags = ()

            rows.append(
                FundingReturnRow(
                    multiple=allotment_row.multiple,
                    pro_rata_shares=allotment_row.allotted_shares,
                    pro_rata_amount=allotment_row.actual_allotment_value,
                    expected_allotment_amount=(
                        allotment_row.expected_allotment_amount
                    ),
                    fd_placement_cost=fd_line.cost_amount,
                    current_account_cost=ca_line.cost_amount,
                    total_cost=total_cost,
                    gmp_per_share=data.gmp_per_share,
                    gmp_label=UNOFFICIAL_GMP_LABEL,
                    gmp_timestamp=data.gmp_timestamp,
                    is_stale=gmp_stale,
                    expected_return=expected_return,
                    net_return=net_return,
                    annualised_return_percent=annualised_pct,
                    status=row_status,
                    reason_code=row_reason,
                    flags=row_flags,
                )
            )

    if any(r.status == "BLOCKED" for r in rows) or total_cost is None:
        model_status = "BLOCKED"
    elif gmp_stale or any(r.status == "STALE" for r in rows):
        model_status = "STALE"
    else:
        model_status = "CALCULATED"

    model_flags: tuple[str, ...] = ("STALE",) if gmp_stale else ()

    return FundingModel(
        case_id=case_id,
        days_blocked=days_blocked,
        fd_placement_line=fd_line,
        current_account_line=ca_line,
        total_cost_of_funds=total_cost,
        rows=tuple(rows),
        assumptions=printable_assumptions,
        assumptions_config=assumptions_cfg,
        breakevens=breakevens,
        gmp_label=UNOFFICIAL_GMP_LABEL,
        gmp_timestamp=data.gmp_timestamp,
        gmp_is_stale=gmp_stale,
        status=model_status,
        flags=model_flags,
    )
