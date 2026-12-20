from decimal import Decimal
from types import SimpleNamespace

from app.modules.generation.note.report_data import profile_passages
from app.modules.generation.note.approval_memo import policy_presentation, policy_threshold
from app.modules.generation.note.assessment import memo_coverage
from app.modules.generation.note.report_data import MemoData, MemoFact
from app.modules.generation.note.template import NoteModel
from app.modules.generation.note.sections import SectionPlan, SectionPayload


def test_profile_uses_real_headings_and_preserves_draft_context():
    text = """Our Business .......... 250
Our Business
The company serves institutional customers through its established operating business.
Our Strengths
The company describes its operating experience and established customer relationships.
Our Strategies
The company plans to expand its operations subject to available resources.
"""
    passages = profile_passages(text)
    assert set(passages) == {"Business", "Strengths", "Strategy"}
    assert "250" not in passages["Business"]


def test_unconfirmed_policy_never_displays_final_pass():
    row = SimpleNamespace(status="PASS", details_json={"limit_percent": "10", "base_key": "net_worth",
        "limit_amount": "1961.495", "proposed_amount": "595"}, threshold_text="10", reason="")
    detail, status = policy_presentation(row, False)
    assert "Provisional" in status
    assert "Policy version unverified" in detail
    assert policy_threshold(row) == "10% of net worth"
    assert policy_presentation(row, True)[1] == "Pass"


def test_coverage_requires_profile_evidence_and_distinct_exposures():
    data = MemoData("Issuer", "MAINBOARD", None)
    data.sector = MemoFact("Industry", refs=("S1 p.2",))
    data.facts[("current_exposure", "N/A")] = MemoFact(Decimal("902.71"))
    data.inputs["annual_ipo_envelope"] = Decimal("100")
    plans = [SectionPlan(k, k, k, True, "", True) for k in ("company", "strengths", "limits")]
    note = NoteModel([(SectionPayload(p), None) for p in plans], report_data=data)
    assert not any(memo_coverage(note).values())
    data.profile.update({k: MemoFact("Cited draft passage", refs=("S1 p.2",)) for k in ("Business", "Strengths", "Strategy")})
    data.inputs.update(internal_mainboard_exposure=Decimal("2328.84"), regulatory_equity_exposure=Decimal("100"))
    assert all(memo_coverage(note).values())


def test_governance_disclosures_keep_roles_and_source_pages():
    from app.modules.generation.note.governance import governance_disclosures
    pages = [(1, "RED HERRING PROSPECTUS\nOUR PROMOTERS: A Person AND B Person"),
             (10, "OUR MANAGEMENT\n1.\nA Person\nDesignation: Executive Director\nAddress: Private"
                  "\n2.\nB Person\nDesignation: Independent Director\nAddress: Private"
                  "\nBrief profiles of our Directors\nA Person is an executive. A Person holds a degree in economics."
                  "\nB Person is a director. B Person has over 20 years of experience in finance.")]
    result = governance_disclosures(pages)
    assert result["promoters"] == ["A Person", "B Person"]
    assert [(d["name"], d["role"], d["page"]) for d in result["directors"]] == [
        ("A Person", "Executive Director", 10), ("B Person", "Independent Director", 10)]
    assert result["directors"][0]["qualifications"]
    assert "Private" not in str(result["directors"])


def test_application_funding_and_listing_scenarios_require_evidence():
    from app.modules.generation.note.assessment import investment_scenarios, funding_scenario, listing_scenarios
    data = MemoData("Issuer", "MAINBOARD", None)
    data.inputs.update(proposed_amount=Decimal("595"), expected_oversubscription_low=Decimal("25"),
                       expected_oversubscription_high=Decimal("50"))
    data.facts[("price_band_cap", "N/A")] = MemoFact(Decimal("700"), refs=("S1 p.1",))
    data.facts[("lot_size", "N/A")] = MemoFact(Decimal("21"), refs=("S2 p.1",))
    scenario = investment_scenarios(data)
    assert scenario["shares"] == 8499981
    assert scenario["rows"][0]["amount"].quantize(Decimal(".01")) == Decimal("23.80")
    assert listing_scenarios(data) is None
    data.inputs.update(treps_rate=Decimal(7), fd_placement_pct=Decimal(90), fd_rate=Decimal(6),
        current_account_pct=Decimal(10), current_account_rate=Decimal(0), funding_days=Decimal(5),
        current_account_days=Decimal(2), annualisation_days=Decimal(5))
    assert funding_scenario(data.inputs)["net_cost"] > 0
    data.facts[("gmp_per_share", "N/A")] = MemoFact(Decimal(495), refs=("S3 p.1",), reviewed=True)
    data.market_snapshots["gmp_per_share"] = "2026-10-15T12:00:00Z"
    assert listing_scenarios(data)["listing_price"] == Decimal(1195)
