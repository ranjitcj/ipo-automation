
"""
Sensitivity analysis for the UC2 calculation engine.

Responsibilities:
- Apply hypothetical changes to resolved inputs.
- Re-evaluate formulas using the existing safe evaluator.
- Calculate absolute and percentage impacts.
- Preserve Decimal precision.
- Never mutate original input values.

No repository persistence.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal, localcontext
from typing import Protocol, runtime_checkable

from app.core.clock import utc_now
from app.core.exceptions import ValidationFailed
from app.core.numeric import round_for_display
from app.core.periods import Period, parse_period
from app.core.units import normalize_unit
from app.modules.calculation.catalogue import FormulaCatalogue
from app.modules.calculation.constants import CALCULATION_PRECISION
from app.modules.calculation.engine import calculate_metric
from app.modules.calculation.evaluator import evaluate_formula
from app.modules.calculation.models import (
    CalculationReason,
    FormulaDefinition,
    FormulaInput,
    ResolvedInput,
)
from app.modules.calculation.resolver import EffectiveFieldValue


@dataclass(frozen=True)
class SensitivityScenario:
    scenario_id: str
    input_name: str
    change_type: str
    change_value: Decimal
    description: str = ""

    def __post_init__(self):
        if not isinstance(self.scenario_id, str) or not self.scenario_id.strip():
            raise ValueError("scenario_id must be non-empty")

        if not isinstance(self.input_name, str) or not self.input_name.strip():
            raise ValueError("input_name must be non-empty")

        if self.change_type not in {"PERCENTAGE", "ABSOLUTE"}:
            raise ValueError("Unsupported sensitivity change_type")

        if not isinstance(self.change_value, Decimal):
            raise TypeError("change_value must be Decimal")

        if not self.change_value.is_finite():
            raise ValueError("change_value must be finite")

        if not isinstance(self.description, str):
            raise TypeError("description must be a string")


@dataclass(frozen=True)
class SensitivityResult:
    scenario_id: str
    status: str
    sensitivity_result: Decimal | None
    absolute_impact: Decimal | None
    percentage_impact: Decimal | None
    reason_code: str | None = None


@dataclass(frozen=True)
class SensitivityReport:
    formula_id: str
    baseline_result: Decimal
    results: tuple[SensitivityResult, ...]


def run_sensitivity_analysis(
    formula: FormulaDefinition,
    inputs: tuple[ResolvedInput, ...],
    scenarios: tuple[SensitivityScenario, ...],
) -> SensitivityReport:

    if not isinstance(formula, FormulaDefinition):
        raise TypeError("formula must be FormulaDefinition")

    if not isinstance(inputs, tuple):
        raise TypeError("inputs must be a tuple")

    if not isinstance(scenarios, tuple):
        raise TypeError("scenarios must be a tuple")

    if not all(isinstance(item, ResolvedInput) for item in inputs):
        raise TypeError("inputs must contain ResolvedInput objects")

    if not all(isinstance(item, SensitivityScenario) for item in scenarios):
        raise TypeError("scenarios must contain SensitivityScenario objects")

    input_names = [item.input_name for item in inputs]

    if len(input_names) != len(set(input_names)):
        raise ValueError("Duplicate resolved input names")

    scenario_ids = [item.scenario_id for item in scenarios]

    if len(scenario_ids) != len(set(scenario_ids)):
        raise ValueError("Duplicate scenario IDs")

    with localcontext() as context:
        context.prec = CALCULATION_PRECISION

        baseline = evaluate_formula(
            formula=formula,
            inputs=list(inputs),
        )

        if baseline.value is None:
            raise ValueError(
                "Baseline formula evaluation failed"
            )

        baseline_result = baseline.value

        results = []

        for scenario in scenarios:

            matching_inputs = [
                item for item in inputs
                if item.input_name == scenario.input_name
            ]

            if not matching_inputs:
                results.append(
                    SensitivityResult(
                        scenario_id=scenario.scenario_id,
                        status="BLOCKED",
                        sensitivity_result=None,
                        absolute_impact=None,
                        percentage_impact=None,
                        reason_code="UNKNOWN_INPUT",
                    )
                )
                continue

            target = matching_inputs[0]

            if scenario.change_type == "PERCENTAGE":
                modified_value = target.value * (
                    Decimal("1")
                    + scenario.change_value / Decimal("100")
                )
            else:
                modified_value = (
                    target.value + scenario.change_value
                )

            modified_inputs = tuple(
                ResolvedInput(
                    input_name=item.input_name,
                    field_key=item.field_key,
                    value=(
                        modified_value
                        if item.input_name == scenario.input_name
                        else item.value
                    ),
                    unit=item.unit,
                    period=item.period,
                    field_id=item.field_id,
                    source_file_id=item.source_file_id,
                    source_page=item.source_page,
                    validation_status=item.validation_status,
                    override_id=item.override_id,
                )
                for item in inputs
            )

            evaluation = evaluate_formula(
                formula=formula,
                inputs=list(modified_inputs),
            )

            if evaluation.value is None:
                results.append(
                    SensitivityResult(
                        scenario_id=scenario.scenario_id,
                        status="BLOCKED",
                        sensitivity_result=None,
                        absolute_impact=None,
                        percentage_impact=None,
                        reason_code=(
                            evaluation.reason_code
                            or "NOT_MEANINGFUL"
                        ),
                    )
                )
                continue

            sensitivity_result = evaluation.value

            absolute_impact = (
                sensitivity_result - baseline_result
            )

            if baseline_result == 0:
                percentage_impact = None
            else:
                percentage_impact = (
                    absolute_impact
                    / abs(baseline_result)
                ) * Decimal("100")

            results.append(
                SensitivityResult(
                    scenario_id=scenario.scenario_id,
                    status="CALCULATED",
                    sensitivity_result=sensitivity_result,
                    absolute_impact=absolute_impact,
                    percentage_impact=percentage_impact,
                )
            )

        return SensitivityReport(
            formula_id=formula.formula_id,
            baseline_result=baseline_result,
            results=tuple(results),
        )


# =========================================================
# 3.13 Valuation sensitivity table
# =========================================================

_MISSING_PRICE_BAND_STATUSES = {
    "not_yet_determined",
    "not_available",
}

_VALUATION_CATALOGUE = FormulaCatalogue(
    formulas={
        "post_offer_market_cap": FormulaDefinition(
            formula_id="post_offer_market_cap",
            expression="price * post_issue_shares",
            inputs=(
                FormulaInput("price", "issue_price"),
                FormulaInput(
                    "post_issue_shares",
                    "post_issue_equity_shares",
                ),
            ),
            result_unit="INR",
            display_places=2,
            formula_name="Post-Offer Market Capitalisation",
        ),
        "pe_ratio": FormulaDefinition(
            formula_id="pe_ratio",
            expression="price / eps",
            inputs=(
                FormulaInput("price", "issue_price"),
                FormulaInput("eps", "eps"),
            ),
            result_unit="ratio",
            display_places=2,
            positive_denominator=True,
            formula_name="Price to Earnings",
        ),
    },
    version="valuation-sensitivity-v1",
)


@dataclass(frozen=True)
class ValuationSensitivityInput:
    """Inputs required to build the price-band valuation sensitivity table."""

    post_issue_equity_shares: int | None = None
    fy26_eps: Decimal | None = None
    interim_eps: Decimal | None = None
    interim_period_label: str = "Q1 FY27"
    price_band_status: str = "verified"
    snapshot_timestamp: datetime | None = None
    snapshot_is_stale: bool | None = None
    snapshot_max_age_hours: int = 24
    fy26_period: Period | None = None
    interim_period: Period | None = None

    def __post_init__(self):
        if self.post_issue_equity_shares is not None:
            if (
                isinstance(self.post_issue_equity_shares, bool)
                or not isinstance(self.post_issue_equity_shares, int)
                or self.post_issue_equity_shares <= 0
            ):
                raise ValidationFailed(
                    "post_issue_equity_shares must be a positive integer"
                )

        for eps_name in ("fy26_eps", "interim_eps"):
            eps_val = getattr(self, eps_name)
            if eps_val is not None:
                if not isinstance(eps_val, Decimal):
                    raise TypeError(f"{eps_name} must be Decimal")
                if not eps_val.is_finite():
                    raise ValidationFailed(f"{eps_name} must be finite")

        if not isinstance(self.interim_period_label, str) or not self.interim_period_label.strip():
            raise ValueError("interim_period_label must be non-empty")

        if not isinstance(self.price_band_status, str) or not self.price_band_status.strip():
            raise ValueError("price_band_status must be non-empty")

        if self.snapshot_timestamp is not None:
            if not isinstance(self.snapshot_timestamp, datetime):
                raise TypeError("snapshot_timestamp must be datetime")
            if (
                self.snapshot_timestamp.tzinfo is None
                or self.snapshot_timestamp.utcoffset() is None
            ):
                raise ValidationFailed(
                    "snapshot_timestamp must be timezone-aware"
                )

        if (
            isinstance(self.snapshot_max_age_hours, bool)
            or not isinstance(self.snapshot_max_age_hours, int)
            or self.snapshot_max_age_hours <= 0
        ):
            raise ValidationFailed(
                "snapshot_max_age_hours must be a positive integer"
            )

        if self.fy26_period is not None and not isinstance(self.fy26_period, Period):
            raise TypeError("fy26_period must be Period")

        if self.interim_period is not None and not isinstance(self.interim_period, Period):
            raise TypeError("interim_period must be Period")


@runtime_checkable
class ValuationSensitivityReader(Protocol):
    """Repository/reader protocol for valuation sensitivity inputs."""

    def get_valuation_inputs(
        self,
        case_id: str,
    ) -> ValuationSensitivityInput:
        """Return validated shares, EPS, and snapshot metadata for case_id."""
        ...


@dataclass(frozen=True)
class SensitivityRow:
    """One price point row of the IPO valuation sensitivity table."""

    price: Decimal
    post_offer_market_cap_inr: Decimal | None
    post_offer_market_cap_million: Decimal | None
    post_offer_market_cap_million_display: Decimal | None
    post_offer_market_cap_crore: Decimal | None
    post_offer_market_cap_crore_display: Decimal | None

    pe_fy26: Decimal | None
    pe_fy26_display: Decimal | None
    pe_fy26_status: str
    pe_fy26_reason_code: str | None

    pe_interim: Decimal | None
    pe_interim_display: Decimal | None
    pe_interim_status: str
    pe_interim_reason_code: str | None
    interim_period_label: str
    interim_annualised: bool

    status: str
    reason_code: str | None = None
    is_stale: bool = False
    flags: tuple[str, ...] = ()


class _InMemoryValuationFieldReader:
    """FieldReader adapter supplying one price point and EPS/shares to calculate_metric."""

    def __init__(
        self,
        price: Decimal,
        shares: int,
        eps: Decimal | None,
        period: Period,
    ):
        self._records = {
            "issue_price": EffectiveFieldValue(
                field_key="issue_price",
                value=price,
                unit="INR",
                period=period,
                field_id="valuation_issue_price",
                validation_status="verified",
            ),
            "post_issue_equity_shares": EffectiveFieldValue(
                field_key="post_issue_equity_shares",
                value=Decimal(shares),
                unit="shares",
                period=period,
                field_id="valuation_post_issue_shares",
                validation_status="verified",
            ),
        }
        if eps is not None:
            self._records["eps"] = EffectiveFieldValue(
                field_key="eps",
                value=eps,
                unit="rupees_per_share",
                period=period,
                field_id="valuation_eps",
                validation_status="verified",
            )

    def has_field_key(self, field_key: str) -> bool:
        return field_key in {"issue_price", "post_issue_equity_shares", "eps"}

    def get_effective_value(
        self,
        case_id: str,
        field_key: str,
        period: Period,
        period_offset: int = 0,
    ) -> EffectiveFieldValue | None:
        return self._records.get(field_key)


def _is_snapshot_stale(
    data: ValuationSensitivityInput,
    reference_time: datetime,
) -> bool:
    """Determine whether the market/valuation snapshot is stale."""

    if data.snapshot_is_stale is True:
        return True

    if data.snapshot_timestamp is None:
        return False

    return (reference_time - data.snapshot_timestamp) > timedelta(
        hours=data.snapshot_max_age_hours
    )


def _evaluate_pe_for_eps(
    case_id: str,
    price: Decimal,
    shares: int,
    eps: Decimal | None,
    period: Period,
    missing_status: str,
) -> tuple[Decimal | None, Decimal | None, str, str | None]:
    """Compute unannualised P/E via calculate_metric, handling <= 0 EPS safely."""

    if eps is None:
        return None, None, missing_status, CalculationReason.MISSING_INPUT

    if eps < Decimal("0"):
        return None, None, "NOT_MEANINGFUL", CalculationReason.NOT_MEANINGFUL

    if eps == Decimal("0"):
        return None, None, "NOT_MEANINGFUL", CalculationReason.DIV_ZERO

    reader = _InMemoryValuationFieldReader(
        price=price,
        shares=shares,
        eps=eps,
        period=period,
    )
    metric = calculate_metric(
        catalogue=_VALUATION_CATALOGUE,
        formula_id="pe_ratio",
        case_id=case_id,
        period=period,
        field_reader=reader,
    )

    if metric.status != "CALCULATED":
        return None, None, metric.status, metric.reason_code

    return metric.result, metric.display_result, "CALCULATED", None


def valuation_sensitivity(
    case_id: str,
    price_points: list[Decimal],
    valuation_input: ValuationSensitivityInput | ValuationSensitivityReader,
    as_of: datetime | None = None,
) -> list[SensitivityRow]:
    """
    Build the valuation sensitivity table across the price band steps.

    Computes for each price:
        - Post-offer market capitalisation (price * post-offer shares) in
          INR, INR million (1 decimal display), and INR crore (2 decimal display).
        - P/E on FY26 EPS.
        - P/E on interim EPS (e.g. Q1 FY27), never annualised and shown as
          NOT_MEANINGFUL when negative or zero.

    Returns BLOCKED rows if the price band is not_yet_determined or the
    snapshot is stale (flagged STALE).

    Raises:
        ValidationFailed: If price_points is empty or contains non-positive
            or non-finite Decimal values.
        TypeError / ValueError: For invalid argument types.
    """

    if not isinstance(case_id, str) or not case_id.strip():
        raise ValueError("case_id cannot be empty")

    if not isinstance(price_points, list):
        raise TypeError("price_points must be a list")

    if not price_points:
        raise ValidationFailed("price_points cannot be empty")

    for price in price_points:
        if not isinstance(price, Decimal):
            raise TypeError("Every price in price_points must be Decimal")
        if not price.is_finite():
            raise ValidationFailed("Price must be finite")
        if price <= Decimal("0"):
            raise ValidationFailed("Price must be greater than zero")

    if isinstance(valuation_input, ValuationSensitivityReader):
        data = valuation_input.get_valuation_inputs(case_id)
    elif isinstance(valuation_input, ValuationSensitivityInput):
        data = valuation_input
    else:
        raise TypeError(
            "valuation_input must be ValuationSensitivityInput or "
            "ValuationSensitivityReader"
        )

    if not isinstance(data, ValuationSensitivityInput):
        raise TypeError(
            "ValuationSensitivityReader must return ValuationSensitivityInput"
        )

    if as_of is None:
        reference_time = utc_now()
    else:
        if not isinstance(as_of, datetime):
            raise TypeError("as_of must be datetime")
        if as_of.tzinfo is None or as_of.utcoffset() is None:
            raise ValidationFailed("as_of must be timezone-aware")
        reference_time = as_of

    stale = _is_snapshot_stale(data, reference_time)

    if data.price_band_status in _MISSING_PRICE_BAND_STATUSES:
        return [
            SensitivityRow(
                price=price,
                post_offer_market_cap_inr=None,
                post_offer_market_cap_million=None,
                post_offer_market_cap_million_display=None,
                post_offer_market_cap_crore=None,
                post_offer_market_cap_crore_display=None,
                pe_fy26=None,
                pe_fy26_display=None,
                pe_fy26_status="BLOCKED",
                pe_fy26_reason_code="PRICE_BAND_NOT_YET_DETERMINED",
                pe_interim=None,
                pe_interim_display=None,
                pe_interim_status="BLOCKED",
                pe_interim_reason_code="PRICE_BAND_NOT_YET_DETERMINED",
                interim_period_label=data.interim_period_label,
                interim_annualised=False,
                status="BLOCKED",
                reason_code="PRICE_BAND_NOT_YET_DETERMINED",
                is_stale=stale,
                flags=("STALE",) if stale else (),
            )
            for price in price_points
        ]

    if stale:
        return [
            SensitivityRow(
                price=price,
                post_offer_market_cap_inr=None,
                post_offer_market_cap_million=None,
                post_offer_market_cap_million_display=None,
                post_offer_market_cap_crore=None,
                post_offer_market_cap_crore_display=None,
                pe_fy26=None,
                pe_fy26_display=None,
                pe_fy26_status="BLOCKED",
                pe_fy26_reason_code="STALE_SNAPSHOT",
                pe_interim=None,
                pe_interim_display=None,
                pe_interim_status="BLOCKED",
                pe_interim_reason_code="STALE_SNAPSHOT",
                interim_period_label=data.interim_period_label,
                interim_annualised=False,
                status="BLOCKED",
                reason_code="STALE_SNAPSHOT",
                is_stale=True,
                flags=("STALE",),
            )
            for price in price_points
        ]

    if data.post_issue_equity_shares is None:
        return [
            SensitivityRow(
                price=price,
                post_offer_market_cap_inr=None,
                post_offer_market_cap_million=None,
                post_offer_market_cap_million_display=None,
                post_offer_market_cap_crore=None,
                post_offer_market_cap_crore_display=None,
                pe_fy26=None,
                pe_fy26_display=None,
                pe_fy26_status="BLOCKED",
                pe_fy26_reason_code="MISSING_POST_ISSUE_SHARES",
                pe_interim=None,
                pe_interim_display=None,
                pe_interim_status="BLOCKED",
                pe_interim_reason_code="MISSING_POST_ISSUE_SHARES",
                interim_period_label=data.interim_period_label,
                interim_annualised=False,
                status="BLOCKED",
                reason_code="MISSING_POST_ISSUE_SHARES",
                is_stale=False,
                flags=(),
            )
            for price in price_points
        ]

    fy26_period = data.fy26_period or parse_period("FY26")
    interim_period = data.interim_period or parse_period(
        data.interim_period_label
    )

    rows: list[SensitivityRow] = []

    for price in price_points:
        mcap_reader = _InMemoryValuationFieldReader(
            price=price,
            shares=data.post_issue_equity_shares,
            eps=data.fy26_eps,
            period=fy26_period,
        )
        mcap_metric = calculate_metric(
            catalogue=_VALUATION_CATALOGUE,
            formula_id="post_offer_market_cap",
            case_id=case_id,
            period=fy26_period,
            field_reader=mcap_reader,
        )

        mcap_inr = mcap_metric.result
        mcap_mn = normalize_unit(mcap_inr, "INR", "INR million")
        mcap_mn_display = round_for_display(mcap_mn, 1)
        mcap_cr = normalize_unit(mcap_inr, "INR", "INR crore")
        mcap_cr_display = round_for_display(mcap_cr, 2)

        pe_fy26, pe_fy26_disp, pe_fy26_status, pe_fy26_reason = (
            _evaluate_pe_for_eps(
                case_id=case_id,
                price=price,
                shares=data.post_issue_equity_shares,
                eps=data.fy26_eps,
                period=fy26_period,
                missing_status="BLOCKED",
            )
        )

        (
            pe_interim,
            pe_interim_disp,
            pe_interim_status,
            pe_interim_reason,
        ) = _evaluate_pe_for_eps(
            case_id=case_id,
            price=price,
            shares=data.post_issue_equity_shares,
            eps=data.interim_eps,
            period=interim_period,
            missing_status="NOT_AVAILABLE",
        )

        if pe_fy26_status == "NOT_MEANINGFUL":
            row_status = "NOT_MEANINGFUL"
            row_reason = pe_fy26_reason
        elif pe_fy26_status == "BLOCKED":
            row_status = "BLOCKED"
            row_reason = pe_fy26_reason
        else:
            row_status = "CALCULATED"
            row_reason = None

        rows.append(
            SensitivityRow(
                price=price,
                post_offer_market_cap_inr=mcap_inr,
                post_offer_market_cap_million=mcap_mn,
                post_offer_market_cap_million_display=mcap_mn_display,
                post_offer_market_cap_crore=mcap_cr,
                post_offer_market_cap_crore_display=mcap_cr_display,
                pe_fy26=pe_fy26,
                pe_fy26_display=pe_fy26_disp,
                pe_fy26_status=pe_fy26_status,
                pe_fy26_reason_code=pe_fy26_reason,
                pe_interim=pe_interim,
                pe_interim_display=pe_interim_disp,
                pe_interim_status=pe_interim_status,
                pe_interim_reason_code=pe_interim_reason,
                interim_period_label=data.interim_period_label,
                interim_annualised=False,
                status=row_status,
                reason_code=row_reason,
                is_stale=False,
                flags=(),
            )
        )

    return rows
