"""
Independent Decimal recomputation script for Tonbo reference metrics.

This module deliberately does NOT import anything from
app.modules.calculation so it serves as an independent verifier for
Section F completion criteria.
"""

from decimal import Decimal, ROUND_HALF_UP, localcontext
from pathlib import Path
from typing import Mapping


def _q(val: Decimal, places: int) -> Decimal:
    return val.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def recompute_tonbo_independently(
    raw: Mapping[tuple[str, int], tuple[Decimal, str, object]],
) -> dict[str, Decimal]:
    """
    Independently compute every catalogued Tonbo metric using pure Python
    Decimal arithmetic directly from raw field values.
    """

    def v(field_key: str, offset: int = 0) -> Decimal:
        return raw[(field_key, offset)][0]

    with localcontext() as ctx:
        ctx.prec = 50

        rev_26, _, p_end = raw[("revenue_from_operations", 0)]
        rev_25 = v("revenue_from_operations", -1)
        rev_24, _, p_start = raw[("revenue_from_operations", -2)]
        cagr_entry = raw.get(("cagr_years", 0))
        if cagr_entry is not None:
            cagr_years = cagr_entry[0]
        else:
            cagr_years = Decimal(p_end.end_date.year - p_start.end_date.year)
        ebitda = v("ebitda", 0)
        pat = v("profit_after_tax", 0)
        total_income = v("total_income", 0)
        total_debt = v("total_debt", 0)
        closing_nw = v("closing_net_worth", 0)
        avg_nw = v("average_net_worth", 0)
        cash = v("cash_and_cash_equivalents", 0)
        pre_shares = v("pre_issue_equity_shares", 0)
        post_shares = v("post_issue_equity_shares", 0)
        pub_shares = v("public_offer_shares", 0)
        prom_shares = v("promoter_holding_shares", 0)
        lock_shares = v("lock_in_shares", 0)
        price = v("issue_price", 0)
        rhp_eps = v("rhp_diluted_eps", 0)
        bvps = v("book_value_per_share", 0)
        p1, p2, p3 = v("peer_1_pe", 0), v("peer_2_pe", 0), v("peer_3_pe", 0)
        anc_shares = v("anchor_allotted_shares", 0)
        anc_cat_shares = v("anchor_category_allotted_shares", 0)
        tot_anc_shares = v("total_anchor_shares", 0)
        top_n_anc = v("top_n_anchor_allocation_value", 0)
        tot_anc_val = v("total_anchor_allocation_value", 0)
        mf_count = v("mf_scheme_count_input", 0)
        rec = v("trade_receivables", 0)
        inv = v("inventories", 0)
        pay = v("trade_payables", 0)
        cfo = v("cash_flow_from_operations", 0)
        top10_cust = v("top10_customer_revenue", 0)

        crore = Decimal("10000000")
        hundred = Decimal("100")

        eps_working = (pat * crore) / post_shares
        pe_working = price / eps_working
        mcap_cr = (price * post_shares) / crore
        ev = mcap_cr + total_debt - cash
        peer_med = sorted([p1, p2, p3])[1]

        unrounded = {
            "revenue_growth": ((rev_26 - rev_25) / rev_25) * hundred,
            "ebitda_margin": (ebitda / rev_26) * hundred,
            "pat_margin": (pat / rev_26) * hundred,
            "pat_margin_on_total_income": (pat / total_income) * hundred,
            "debt_to_equity": total_debt / closing_nw,
            "ronw_closing": (pat / closing_nw) * hundred,
            "ronw_average": (pat / avg_nw) * hundred,
            "cagr": (((rev_26 / rev_24) ** (Decimal("1") / cagr_years)) - Decimal("1")) * hundred,
            "nav_per_share": (closing_nw * crore) / pre_shares,
            "eps_pat_over_post_issue_shares": eps_working,
            "pe_rhp_diluted_basis": price / rhp_eps,
            "pe_working_basis": pe_working,
            "post_offer_market_cap": mcap_cr,
            "enterprise_value": ev,
            "ev_ebitda": ev / ebitda,
            "price_to_book": price / bvps,
            "peer_median_pe": peer_med,
            "premium_discount_to_peer": ((pe_working / peer_med) - Decimal("1")) * hundred,
            "free_float_offer_basis": (pub_shares / post_shares) * hundred,
            "free_float_policy_basis": ((post_shares - prom_shares - lock_shares) / post_shares) * hundred,
            "allocation_value": (anc_shares * price) / crore,
            "anchor_category_shares": (anc_cat_shares / tot_anc_shares) * hundred,
            "top5_top10_concentration": (top_n_anc / tot_anc_val) * hundred,
            "mf_scheme_count": mf_count,
            "working_capital_days": ((rec + inv - pay) / rev_26) * Decimal("365"),
            "cash_conversion": (cfo / ebitda) * hundred,
            "top10_customer_share": (top10_cust / rev_26) * hundred,
        }

    places_map = {
        "mf_scheme_count": 0,
        "working_capital_days": 1,
    }
    return {
        k: _q(val, places_map.get(k, 2))
        for k, val in unrounded.items()
    }


def main() -> int:
    import sys

    backend_dir = Path(__file__).resolve().parents[1]
    if str(backend_dir) not in sys.path:
        sys.path.insert(0, str(backend_dir))

    from app.modules.calculation.catalogue import load_formula_catalogue
    from app.modules.calculation.engine import compute_all
    from tests.fixtures.tonbo.synthetic_unverified import (
        FY26,
        TONBO_CASE_ID,
        TONBO_RAW_FIELDS,
        TonboFieldReader,
    )

    catalogue = load_formula_catalogue(
        backend_dir / "app" / "config_data" / "formula_catalogue.yaml"
    )
    metrics = compute_all(
        case_id=TONBO_CASE_ID,
        catalogue=catalogue,
        field_reader=TonboFieldReader(),
        periods=[FY26],
    )
    independent = recompute_tonbo_independently(TONBO_RAW_FIELDS)
    tolerance = Decimal("0.01")

    for metric in metrics:
        expected = independent[metric.formula_id]
        diff = abs(metric.display_result - expected)
        if diff > tolerance:
            raise AssertionError(
                f"Mismatch on {metric.formula_id}: "
                f"engine={metric.display_result}, independent={expected}"
            )

    print(f"Verified {len(metrics)} Tonbo metrics within tolerance {tolerance}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
