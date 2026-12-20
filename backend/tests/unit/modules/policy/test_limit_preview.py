from decimal import Decimal
from app.modules.policy.preview import limit_previews


def test_limit_preview_keeps_scopes_and_missing_inputs_separate():
    inputs = {"net_worth": "1000", "proposed_amount": "50",
              "current_exposure": "100", "internal_mainboard_exposure": "80"}
    rows = {r["rule"]: r for r in limit_previews("MAINBOARD", inputs)}
    single = rows["Internal Single IPO Exposure Limit"]
    assert single["limit"] == Decimal("100") and single["headroom"] == Decimal("50")
    aggregate = rows["Internal Aggregate Equity Exposure Limit"]
    assert aggregate["combined"] == Decimal("130") and aggregate["headroom"] == Decimal("20")
    assert rows["Regulatory Capital Market Exposure Limit"]["combined"] == Decimal("150")
    assert rows["Regulatory Aggregate Equity Exposure Limit"]["headroom"] is None
    assert all(r["status"] != "PASS" for r in rows.values())
    sme = limit_previews("SME", inputs)
    assert sme[0]["percent"] == Decimal("1.5")
    assert sme[1]["headroom"] is None
