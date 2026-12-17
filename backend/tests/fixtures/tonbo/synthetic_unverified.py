"""
SYNTHETIC UNVERIFIED Tonbo Imaging India Limited reference fixture (R-10).

Values here are synthetic / unverified against the primary RHP, anchor letter,
and exposure slide. Tests using this fixture are recorded in TEST_LEDGER.md
as `passed on unverified fixture` until verified against RHP citations.
All numeric values use Decimal. No floats permitted.
"""

from decimal import Decimal

from app.core.periods import Period, parse_period
from app.modules.calculation.models import PeerEntry
from app.modules.calculation.resolver import EffectiveFieldValue


FIXTURE_STATUS = "synthetic_unverified"
TONBO_CASE_ID = "TONBO-REF-2026"

FY26 = parse_period("FY26")
FY25 = parse_period("FY25")
FY24 = parse_period("FY24")
AS_AT_MAR_26 = parse_period("As at March 31, 2026")


# Raw Tonbo synthetic_unverified field values keyed by (field_key, period_offset)
# relative to FY26.
TONBO_RAW_FIELDS: dict[tuple[str, int], tuple[Decimal, str, Period]] = {
    ("revenue_from_operations", 0): (Decimal("362.64"), "INR crore", FY26),
    ("revenue_from_operations", -1): (Decimal("300.00"), "INR crore", FY25),
    ("revenue_from_operations", -2): (Decimal("240.00"), "INR crore", FY24),
    ("ebitda", 0): (Decimal("104.61"), "INR crore", FY26),
    ("profit_after_tax", 0): (Decimal("50.88"), "INR crore", FY26),
    ("total_income", 0): (Decimal("370.04"), "INR crore", FY26),
    ("total_debt", 0): (Decimal("42.50"), "INR crore", AS_AT_MAR_26),
    ("closing_net_worth", 0): (Decimal("245.00"), "INR crore", AS_AT_MAR_26),
    ("average_net_worth", 0): (Decimal("220.00"), "INR crore", FY26),
    ("cash_and_cash_equivalents", 0): (Decimal("65.20"), "INR crore", AS_AT_MAR_26),
    ("pre_issue_equity_shares", 0): (Decimal("45109654"), "shares", AS_AT_MAR_26),
    ("post_issue_equity_shares", 0): (Decimal("57282100"), "shares", FY26),
    ("public_offer_shares", 0): (Decimal("12172446"), "shares", FY26),
    ("promoter_holding_shares", 0): (Decimal("32000000"), "shares", FY26),
    ("lock_in_shares", 0): (Decimal("13109654"), "shares", FY26),
    ("issue_price", 0): (Decimal("700"), "INR", FY26),
    ("rhp_diluted_eps", 0): (Decimal("8.88"), "rupees_per_share", FY26),
    ("book_value_per_share", 0): (Decimal("54.31"), "rupees_per_share", AS_AT_MAR_26),
    ("peer_1_pe", 0): (Decimal("55.20"), "ratio", FY26),
    ("peer_2_pe", 0): (Decimal("64.50"), "ratio", FY26),
    ("peer_3_pe", 0): (Decimal("72.10"), "ratio", FY26),
    ("anchor_allotted_shares", 0): (Decimal("3651733"), "shares", FY26),
    ("anchor_category_allotted_shares", 0): (Decimal("1825866"), "shares", FY26),
    ("total_anchor_shares", 0): (Decimal("3651733"), "shares", FY26),
    ("top_n_anchor_allocation_value", 0): (Decimal("168.50"), "INR crore", FY26),
    ("total_anchor_allocation_value", 0): (Decimal("255.62"), "INR crore", FY26),
    ("mf_scheme_count_input", 0): (Decimal("14"), "count", FY26),
    ("trade_receivables", 0): (Decimal("95.40"), "INR crore", AS_AT_MAR_26),
    ("inventories", 0): (Decimal("78.10"), "INR crore", AS_AT_MAR_26),
    ("trade_payables", 0): (Decimal("52.30"), "INR crore", AS_AT_MAR_26),
    ("cash_flow_from_operations", 0): (Decimal("71.25"), "INR crore", FY26),
    ("top10_customer_revenue", 0): (Decimal("210.45"), "INR crore", FY26),
}

TONBO_SYNTHETIC_PEERS: tuple[PeerEntry, ...] = (
    PeerEntry(name="Synthetic Peer A", pe=Decimal("55.20"), period=FY26, include=True, rationale="Comparable defence peer"),
    PeerEntry(name="Synthetic Peer B", pe=Decimal("64.50"), period=FY26, include=True, rationale="Comparable defence peer"),
    PeerEntry(name="Synthetic Peer C", pe=Decimal("72.10"), period=FY26, include=True, rationale="Comparable defence peer"),
)


# Expected display-rounded output on synthetic_unverified fixture
TONBO_EXPECTED_DISPLAY: dict[str, Decimal] = {
    "revenue_growth": Decimal("20.88"),
    "ebitda_margin": Decimal("28.85"),
    "pat_margin": Decimal("14.03"),
    "pat_margin_on_total_income": Decimal("13.75"),
    "debt_to_equity": Decimal("0.17"),
    "ronw_closing": Decimal("20.77"),
    "ronw_average": Decimal("23.13"),
    "cagr": Decimal("22.92"),
    "nav_per_share": Decimal("54.31"),
    "eps_pat_over_post_issue_shares": Decimal("8.88"),
    "pe_rhp_diluted_basis": Decimal("78.83"),
    "pe_working_basis": Decimal("78.81"),
    "post_offer_market_cap": Decimal("4009.75"),
    "enterprise_value": Decimal("3987.05"),
    "ev_ebitda": Decimal("38.11"),
    "price_to_book": Decimal("12.89"),
    "peer_median_pe": Decimal("64.50"),
    "premium_discount_to_peer": Decimal("22.18"),
    "free_float_offer_basis": Decimal("21.25"),
    "free_float_policy_basis": Decimal("21.25"),
    "allocation_value": Decimal("255.62"),
    "anchor_category_shares": Decimal("50.00"),
    "top5_top10_concentration": Decimal("65.92"),
    "mf_scheme_count": Decimal("14"),
    "working_capital_days": Decimal("122.0"),
    "cash_conversion": Decimal("68.11"),
    "top10_customer_share": Decimal("58.03"),
}


class TonboFieldReader:
    """In-memory FieldReader backed by synthetic_unverified TONBO_RAW_FIELDS."""

    def __init__(
        self,
        overrides: dict[tuple[str, int], EffectiveFieldValue] | None = None,
        peers: tuple[PeerEntry, ...] | None = TONBO_SYNTHETIC_PEERS,
    ):
        self._records: dict[tuple[str, int], EffectiveFieldValue] = {}
        self._peers = peers
        for idx, ((field_key, offset), (value, unit, period)) in enumerate(
            TONBO_RAW_FIELDS.items(), start=1
        ):
            self._records[(field_key, offset)] = EffectiveFieldValue(
                field_key=field_key,
                value=value,
                unit=unit,
                period=period,
                field_id=f"tonbo_field_{idx:03d}",
                source_file_id="tonbo_synthetic_unverified",
                source_page=10 + idx,
                validation_status="verified",
            )
        if overrides:
            self._records.update(overrides)

    def has_field_key(self, field_key: str) -> bool:
        if field_key in {"peers", "cagr_years"}:
            return True
        return any(fk == field_key for fk, _ in self._records)

    def get_peers(self, case_id: str) -> tuple[PeerEntry, ...] | None:
        return self._peers

    def get_effective_value(
        self,
        case_id: str,
        field_key: str,
        period: Period,
        period_offset: int = 0,
    ) -> EffectiveFieldValue | None:
        if period_offset == 0:
            for (fk, _), rec in self._records.items():
                if fk == field_key and rec.period == period:
                    return rec
        return self._records.get((field_key, period_offset))
