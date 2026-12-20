"""Source-backed assessments for the investment approval memo."""
import json
from decimal import Decimal, InvalidOperation
from app.modules.calculation.offer_scenarios import offer_scenarios, KEYS

def decimal_value(value):
    try:
        number = Decimal(str(value))
        return number if number.is_finite() else None
    except (InvalidOperation, TypeError, ValueError):
        return None

def anchor_assessment(data):
    category = data.get("anchor_category_allotted_shares")
    ranked = data.get("top_n_anchor_allocation_value")
    total_fact = data.get("anchor_allotted_shares")
    if not category:
        return None
    try:
        payload = json.loads(category.value)
        total = decimal_value(payload.get("total_shares"))
        groups = payload.get("shares", {})
        if not total or total <= 0 or not isinstance(groups, dict) or not groups:
            return None
        shares = {k: decimal_value(v) for k, v in groups.items()}
        if any(v is None or v < 0 for v in shares.values()) or sum(shares.values()) != total:
            return None
        if total_fact and decimal_value(total_fact.value) != total:
            return None
        refs = list(category.refs)
        pages = payload.get("pages", [])
        if category.refs and isinstance(pages, list):
            label = category.refs[0].split(" p.")[0]
            refs.extend(label + " p." + str(p) for p in pages if str(p).isdigit())
        rankings = []
        if ranked:
            ranks = json.loads(ranked.value).get("allocations", {})
            for n in ("5", "10"):
                row = ranks.get(n)
                if not isinstance(row, dict):
                    continue
                count = decimal_value(row.get("shares"))
                amount = decimal_value(row.get("amount_inr_crore"))
                if count is not None and 0 <= count <= total and amount is not None and amount >= 0:
                    rankings.append((int(n), count, amount, count * 100 / total))
            refs.extend(ranked.refs)
        if total_fact:
            refs.extend(total_fact.refs)
        return {"total": total, "categories": [(k, v, v * 100 / total) for k, v in sorted(shares.items())],
                "rankings": rankings, "refs": tuple(dict.fromkeys(refs)),
                "reviewed": category.reviewed and (not ranked or ranked.reviewed)
                            and (not total_fact or total_fact.reviewed)}
    except (ValueError, TypeError, AttributeError, InvalidOperation):
        return None

def indicative_offers(data):
    facts = {key: data.get(key) for key in KEYS}
    if not all(facts.values()):
        return None
    values = {key: fact.value for key, fact in facts.items()}
    if not all(isinstance(values[k], Decimal) for k in KEYS if k != "issue_type"):
        return None
    result = offer_scenarios(values)
    if not result:
        return None
    return {"values": result, "refs": tuple(dict.fromkeys(ref for f in facts.values() for ref in f.refs)),
            "reviewed": all(f.reviewed for f in facts.values())}

def financial_risks(data):
    from .report_data import periods_for
    risks = []
    for period in periods_for(data):
        for key, label in (("profit_after_tax", "Loss after tax"),
                           ("cash_flow_from_operations", "Operating cash outflow")):
            fact = data.get(key, period)
            if fact and isinstance(fact.value, Decimal) and fact.value < 0:
                risks.append((label, period, fact))
    return risks

def memo_coverage(note):
    """Measure populated memo sections using the same data the renderer uses."""
    from .report_data import periods_for
    data = note.report_data
    if not data:
        return {}
    has = lambda key: data.get(key) is not None
    periods = periods_for(data)
    financial = any(data.get("revenue_from_operations", p) and data.get("profit_after_tax", p) for p in periods)
    full = [p for p in periods if p.startswith("FY")]
    trends = len(full) >= 2 and any(data.get(k, full[-1]) and data.get(k, full[-2])
                                   for k in ("revenue_from_operations", "profit_after_tax"))
    policies = bool(data.policies) and all(p.status in {"PASS", "FAIL", "CONDITIONAL", "NOT_APPLICABLE"}
                                          for p in data.policies)
    risks = bool(financial_risks(data)) or any(
        f.tag == "CALC" and f.source for payload, _ in note.sections if payload.plan.binding == "risks"
        for f in payload.facts)
    questions = risks or any(f.tag == "QUESTION" and f.source
        for payload, _ in note.sections if payload.plan.binding == "questions" for f in payload.facts)
    band = (has("price_band_floor") and has("price_band_cap")) or has("issue_price")
    checks = {
        "executive_summary": bool(data.identity and band),
        "promoters": has("promoter_holding_shares") and (has("promoters") or "Promoters" in data.profile) and (has("board_of_directors") or "Board" in data.profile),
        "company": bool(data.sector and "Business" in data.profile),
        "objects": has("objects_of_the_offer") or (has("issue_type") and data.get("issue_type").value == "OFS" and has("fresh_issue_amount")),
        "strengths": bool("Strengths" in data.profile and "Strategy" in data.profile), "financials": bool(financial),
        "valuation": bool(band and any(data.get("rhp_diluted_eps", p) for p in full) and has("peers")),
        "anchor": anchor_assessment(data) is not None,
        "limits": has("current_exposure") and all(data.inputs.get(k) is not None for k in ("internal_mainboard_exposure", "regulatory_equity_exposure", "annual_ipo_envelope")),
        "proposal": data.inputs.get("proposed_amount") is not None,
        "policy": policies, "deviations": policies,
        "risks": risks, "questions": questions,
        "recommendation": bool(data.inputs.get("reviewer_recommendation")),
        "annexures": bool(financial),
        "lead_manager": bool(data.inputs.get("lead_manager_track_record")),
        "market_maker": bool(data.inputs.get("market_maker_track_record")),
    }
    return {p.plan.id: bool(checks.get(p.plan.id, False)) for p, _ in note.sections if p.plan.applicable}


def investment_scenarios(data):
    """Calculate indicative application and allotment scenarios from recorded inputs."""
    amount = decimal_value(data.inputs.get("proposed_amount"))
    price_fact = data.get("price_band_cap")
    lot_fact = data.get("lot_size")
    price = decimal_value(price_fact.value) if price_fact else None
    lot = decimal_value(lot_fact.value) if lot_fact else None
    if not amount or amount < 0 or not price or price <= 0 or not lot or lot <= 0 or lot != int(lot):
        return None
    shares = int(amount * Decimal("10000000") / price / lot) * int(lot)
    applied = Decimal(shares) * price / Decimal("10000000")
    rows = []
    for key in ("expected_oversubscription_low", "expected_oversubscription_high"):
        multiple = decimal_value(data.inputs.get(key))
        if multiple and multiple >= 1 and multiple not in [r["multiple"] for r in rows]:
            rows.append({"multiple": multiple, "shares": Decimal(shares) / multiple,
                         "amount": applied / multiple})
    return {"amount": amount, "price": price, "lot": lot, "shares": shares,
            "applied": applied, "rows": rows, "refs": price_fact.refs + lot_fact.refs}


def funding_scenario(inputs):
    """Calculate costs only with explicit funding rates, allocations and day counts."""
    keys = ("proposed_amount", "treps_rate", "fd_placement_pct", "fd_rate",
            "current_account_pct", "current_account_rate", "funding_days", "current_account_days")
    values = {k: decimal_value(inputs.get(k)) for k in keys}
    if any(v is None or v < 0 for v in values.values()):
        return None
    if values["fd_placement_pct"] + values["current_account_pct"] != 100:
        return None
    amount = values["proposed_amount"]
    borrowing = amount * values["treps_rate"] * values["funding_days"] / Decimal("36500")
    fd = amount * values["fd_placement_pct"] * values["fd_rate"] * values["funding_days"] / Decimal("3650000")
    current = amount * values["current_account_pct"] * values["current_account_rate"] * values["current_account_days"] / Decimal("3650000")
    return {"borrowing": borrowing, "fd_interest": fd, "current_interest": current,
            "net_cost": borrowing - fd - current}


def financial_comparison(data):
    """Return comparable, source-linked financial trends without annualising interim data."""
    from .report_data import periods_for
    periods = periods_for(data)
    annual = [p for p in periods if p.startswith("FY")]
    if len(annual) < 2:
        return []
    previous, latest = annual[-2:]
    rows = []
    for key, label in (("revenue_from_operations", "Revenue"), ("ebitda", "EBITDA"),
                       ("profit_after_tax", "PAT"), ("cash_flow_from_operations", "Operating cash flow"),
                       ("total_debt", "Debt"), ("cash_and_cash_equivalents", "Cash"),
                       ("trade_receivables", "Trade receivables"), ("inventories", "Inventories")):
        a, b = data.get(key, previous), data.get(key, latest)
        if not a or not b or a.unit != b.unit or not isinstance(a.value, Decimal) or not isinstance(b.value, Decimal):
            continue
        change = (b.value - a.value) * 100 / abs(a.value) if a.value else None
        rows.append((label, previous, latest, a, b, change))
    return rows


def listing_scenarios(data):
    """Return illustrative returns only for a verified, dated GMP snapshot."""
    if data.market_snapshots.get("historical_gmp"):
        return None
    scenario = investment_scenarios(data)
    gmp = data.get("gmp_per_share")
    stamp = data.market_snapshots.get("gmp_per_share")
    if not scenario or not gmp or not gmp.reviewed or not stamp:
        return None
    premium = decimal_value(gmp.value)
    if premium is None:
        return None
    cost = funding_scenario(data.inputs)
    days = decimal_value(data.inputs.get("annualisation_days"))
    rows = []
    for row in scenario["rows"]:
        gross = row["amount"] * premium / scenario["price"]
        net = gross - cost["net_cost"] if cost else None
        annual = net / scenario["amount"] * 365 / days * 100 if net is not None and days and days > 0 else None
        rows.append({"multiple": row["multiple"], "gross": gross, "net": net, "annual_percent": annual})
    return {"listing_price": scenario["price"] + premium, "premium": premium, "timestamp": stamp,
            "refs": gmp.refs, "rows": rows}
