from decimal import Decimal
from openpyxl import Workbook
from app.modules.parsing.readers.subscription_table import subscription_rows
from app.modules.generation.excel.sheets.anchor import structured_anchor_rows, write_anchor


def test_nse_table_checks_ratios_and_preserves_pages():
    pages = [(1, "NO OF SHARES OFFERED / RESERVED\nQualified Institutional Buyers(QIBs)\n24,32,009\n50,72,56,575\n208.58"),
             (2, "Employees\n14,000\n5,68,365\n40.60\nTotal\n85,26,033\n82,60,32,942\n96.88")]
    rows = subscription_rows(pages)
    assert [(r["category"], r["multiple"], r["page"]) for r in rows] == [
        ("QIB", Decimal("208.58"), 1), ("EMPLOYEE", Decimal("40.60"), 2),
        ("TOTAL", Decimal("96.88"), 2)]


def test_nse_table_rejects_unlabelled_and_inconsistent_rows():
    assert subscription_rows([(1, "Total 100 200 9.00")]) == []
    assert subscription_rows([(1, "NO OF SHARES OFFERED\nTotal 100 200 9.00")]) == []


def test_anchor_sheet_preserves_unverified_source_and_rankings():
    fields = [
        dict(field_key="anchor_category_allotted_shares", status="extracted_unverified",
             document_id="doc", page=1, value='{"shares":{"mf":"60","other":"40"},"total_shares":"100"}'),
        dict(field_key="top_n_anchor_allocation_value", status="extracted_unverified",
             document_id="doc", page=2, value='{"allocations":{"5":{"amount_inr_crore":"2.5","shares":"50"}}}')]
    rows = structured_anchor_rows(fields)
    assert rows[0]["percent"] == Decimal("60.00")
    assert rows[0]["status"] == "extracted_unverified"
    ws = Workbook().active
    write_anchor(ws, [], fields)
    assert ws["A2"].value == "mf"
    assert any(c.value == "Top N" for row in ws for c in row)
    assert any(c.value == "doc p.2" for row in ws for c in row)


def test_anchor_rejects_unreconciled_totals():
    assert structured_anchor_rows([dict(field_key="anchor_category_allotted_shares",
        status="verified", value='{"shares":{"mf":"60"},"total_shares":"100"}')]) == []


def test_market_sheet_keeps_timestamp_and_status():
    from app.modules.generation.excel.sheets.market_data import write_market_data
    ws = Workbook().active
    write_market_data(ws, [dict(field_key="subscription_multiple", value=Decimal("96.88"),
        unit="ratio", status="extracted_unverified", document_id="nse", page=2,
        retrieved_at="2026-12-20T07:20:00Z", excerpt="TOTAL 96.88x")])
    assert ws["D2"].value == "extracted_unverified"
    assert ws["G2"].value == "2026-12-20T07:20:00Z"
    assert ws["H2"].value == "TOTAL 96.88x"
