from dataclasses import dataclass

@dataclass(frozen=True)
class ContentCheck:
    item: str
    present: bool

def completeness_score(note):
    if getattr(note, "report_data", None) is not None and note.sections:
        from .assessment import memo_coverage
        detail = memo_coverage(note)
        return (100 * sum(detail.values()) / len(detail) if detail else 0), detail
    detail = {}
    for payload, _ in note.sections:
        detail[payload.plan.id] = bool(payload.facts or
            (not payload.plan.applicable and payload.reason == "Not applicable"))
    return (100 * sum(detail.values()) / len(detail) if detail else 0), detail

def check_policy_note_contents(note, regime="MAINBOARD"):
    if getattr(note, "report_data", None) is not None and note.sections:
        from .assessment import memo_coverage
        data = note.report_data
        coverage = memo_coverage(note)
        checks = {"fundamentals": coverage.get("company", False),
                  "issue price and peers": coverage.get("valuation", False),
                  "industry": coverage.get("company", False),
                  "growth prospects": bool(data.inputs.get("growth_prospects")),
                  "track record": coverage.get("financials", False),
                  "board": data.get("board_of_directors") is not None,
                  "promoters": coverage.get("promoters", False),
                  "risk factors": coverage.get("risks", False),
                  "exposure": coverage.get("limits", False),
                  "listing price": data.get("issue_price") is not None,
                  "stop loss": data.inputs.get("acquisition_price") is not None}
        if regime.upper() == "SME":
            checks.update({"lead-manager track record": coverage.get("lead_manager", False),
                           "market-maker track record": coverage.get("market_maker", False),
                           "anchor investors": coverage.get("anchor", False)})
        return [ContentCheck(k, bool(v)) for k, v in checks.items()]
    present = {p.plan.id for p, _ in note.sections if p.facts}
    mapping = {"fundamentals":"company","issue price and peers":"valuation","industry":"company",
      "growth prospects":"strengths","track record":"financials","board":"promoters",
      "promoters":"promoters","risk factors":"risks","exposure":"limits","listing price":"proposal",
      "stop loss":"proposal"}
    if regime.upper() == "SME":
        mapping.update({"lead-manager track record":"lead_manager","market-maker track record":"market_maker",
                        "anchor investors":"anchor"})
    return [ContentCheck(k,v in present) for k,v in mapping.items()]
