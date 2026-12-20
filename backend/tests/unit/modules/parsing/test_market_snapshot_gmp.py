from datetime import datetime
from decimal import Decimal
from app.modules.parsing.readers.market_snapshot import read_ipomatrix_gmp, issuer_matches

TEXT = """IPO GMP Trend 13 Days
GMP Date
IPO Price
GMP
Subscription
Est. Listing Price
Est. Profit*
Last Updated
23-10-2026
Listed
₹700.00
₹452

132.81x
₹1,152.00 (+64.57%)
₹9,492
23-Oct-2026 9:37
22-10-2026
₹700.00
₹450
132.81x
₹1,150.00 (+64.29%)
₹9,450
22-Oct-2026 23:37
https://www.ipomatrix.com/ipo/tonbo-imaging-india-ipo/3215/
"""

def test_latest_historical_row_and_citation():
    updated, value, page, url, excerpt = read_ipomatrix_gmp([(4, TEXT)])
    assert updated == datetime(2026, 10, 23, 9, 37)
    assert value == Decimal("452") and page == 4
    assert "ipomatrix.com" in url and "₹452" in excerpt

def test_requires_source_heading_and_matching_date():
    assert read_ipomatrix_gmp([(4, TEXT.replace("ipomatrix.com", "example.com"))]) is None
    assert read_ipomatrix_gmp([(4, TEXT.replace("IPO GMP Trend", "Comments"))]) is None
    result = read_ipomatrix_gmp([(4, TEXT.replace("23-Oct-2026 9:37", "24-Oct-2026 9:37"))])
    assert result[1] == Decimal("450")

def test_conflicting_latest_rows_are_not_selected():
    duplicate = TEXT.replace("₹452", "₹453")
    assert read_ipomatrix_gmp([(4, TEXT), (5, duplicate)]) is None

def test_issuer_url_match():
    assert issuer_matches("https://www.ipomatrix.com/ipo/tonbo-imaging-india-ipo/3215/", "Tonbo Imaging India Limited")
    assert not issuer_matches("https://www.ipomatrix.com/ipo/other-company-ipo/3215/", "Tonbo Imaging India Limited")

def test_reader_requires_matching_case_and_source(monkeypatch):
    from types import SimpleNamespace as NS
    from app.modules.extraction import readers
    import app.modules.parsing.readers._pages as pages
    document = NS(case_id="case", retrieved_at=datetime(2026, 12, 20), source_label="IPO Matrix")
    monkeypatch.setattr(pages, "load_document", lambda session, doc_id: document)
    monkeypatch.setattr(readers, "load_page_texts", lambda session, doc_id: [(4, TEXT)])
    session = NS(get=lambda model, key: NS(issuer_name="Tonbo Imaging India Limited"))
    task = NS(document_id="doc", field=NS(field_key="gmp_per_share"), period="", basis="consolidated")
    candidate = readers.read_structured(task, session, "SNAPSHOT")
    assert candidate.value == Decimal("452") and "historical" in candidate.excerpt
    document.source_label = "InvestorGain"
    assert readers.read_structured(task, session, "SNAPSHOT") is None
    document.source_label = "IPO Matrix"
    document.retrieved_at = None
    assert readers.read_structured(task, session, "SNAPSHOT") is None

def test_historical_gmp_does_not_generate_listing_forecast():
    from app.modules.generation.note.report_data import MemoData, MemoFact
    from app.modules.generation.note.assessment import listing_scenarios
    data = MemoData("Example", "MAINBOARD", None)
    data.market_snapshots["historical_gmp"] = {"value": Decimal("452")}
    data.facts[("gmp_per_share", "N/A")] = MemoFact(Decimal("452"), "rupees_per_share", ("S1 p.4",), True)
    data.market_snapshots["gmp_per_share"] = "2026-12-20T19:54:00"
    assert listing_scenarios(data) is None
