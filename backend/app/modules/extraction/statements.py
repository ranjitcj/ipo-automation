"""Statement and offer cross-checks using the common extraction service."""
from decimal import Decimal
from dataclasses import replace

STATEMENT_KEYS = frozenset({
    "revenue_from_operations", "total_income", "ebitda", "profit_after_tax",
    "closing_net_worth", "total_debt", "cash_and_cash_equivalents",
    "cash_flow_from_operations", "rhp_diluted_eps", "trade_receivables",
    "inventories", "trade_payables",
})
ISSUE_KEYS = frozenset({
    "fresh_issue_amount", "ofs_amount", "total_issue_size", "issue_price", "lot_size",
    "pre_issue_equity_shares", "post_issue_equity_shares", "public_offer_shares",
    "promoter_holding_shares",
})


def extract_financial_statements(case_id, *, session, **kwargs):
    from app.modules.extraction.service import run_extraction
    return run_extraction(case_id, session=session, field_keys=STATEMENT_KEYS, **kwargs)


def extract_issue_structure(case_id, *, session, **kwargs):
    from app.modules.extraction.service import run_extraction
    return run_extraction(case_id, session=session, field_keys=ISSUE_KEYS, **kwargs)


def check_share_capital(pre, fresh, post):
    if any(v is None for v in (pre, fresh, post)):
        return None
    return Decimal(pre) + Decimal(fresh) == Decimal(post)


def check_offer_categories(total, categories):
    if total is None or any(v is None for v in categories):
        return None
    return sum((Decimal(v) for v in categories), Decimal(0)) == Decimal(total)


def validate_issue_structure(records):
    """Flag inconsistent share counts when all operands are available in shares."""
    from dataclasses import replace
    by_key = {r.task.field.field_key: r for r in records if r.value is not None}
    checks = [
        (("pre_issue_equity_shares", "fresh_issue_shares", "post_issue_equity_shares"),
         lambda v: check_share_capital(*v)),
        (("fresh_issue_shares", "ofs_shares", "public_offer_shares"),
         lambda v: check_offer_categories(v[2], v[:2])),
        (("public_offer_shares", "anchor_shares", "qib_ex_anchor_shares",
          "nii_shares", "retail_shares", "employee_shares"),
         lambda v: check_offer_categories(v[0], v[1:])),
    ]
    failed = set()
    for keys, check in checks:
        if not all(k in by_key and by_key[k].unit == "shares" for k in keys):
            continue
        if check([by_key[k].value for k in keys]) is False:
            failed.update(keys)
    return [replace(r, value=None, status="conflict", source=None,
                    confidence=Decimal("0.30"),
                    flags=tuple(dict.fromkeys((*r.flags, "CONFLICT"))))
            if r.task.field.field_key in failed else r for r in records]
