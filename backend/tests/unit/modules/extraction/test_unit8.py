from dataclasses import replace
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.modules.calculation.field_catalogue import FieldCatalogEntry
from app.modules.extraction.confidence import score_confidence
from app.modules.extraction.models import Candidate, ExtractionTask
from app.modules.extraction.reconciler import reconcile_routes
from app.modules.extraction.route_a import route_a_extract
from app.modules.extraction.route_b_text import route_b_independent_extract
from app.modules.extraction.route_b import verify_excerpt_in_page
from app.modules.extraction.statements import check_share_capital, check_offer_categories
from app.modules.parsing.tables import RawTable


@pytest.fixture
def task():
    f = FieldCatalogEntry("revenue_from_operations", "Revenue from operations", "financial",
                          "INR million", "EXTRACTED", "CRITICAL",
                          aliases=("revenue",))
    return ExtractionTask(f, "doc", (1,), period="FY26")


def test_routes_agree(task):
    cells = tuple({"row": r, "col": c, "text": v, "bbox": None}
                  for r, row in enumerate([["Particulars", "FY2026", "FY2025"],
                                           ["Revenue", "3626.48", "4690.80"]])
                  for c, v in enumerate(row))
    table = RawTable(1, cells, ("Revenue",), ("Particulars", "FY2026", "FY2025"), "lines", Decimal(1))
    class Table:
        def extract(self):
            return [["Particulars", "FY2026", "FY2025"], ["Revenue", "3626.48", "4690.80"]]
    page = SimpleNamespace(number=0, find_tables=lambda: SimpleNamespace(tables=[Table()]))
    a = route_a_extract(task, [table])
    b = route_b_independent_extract(task, [page])
    assert a.value == b.value == Decimal("3626.48")
    assert reconcile_routes(task, a, b).confidence == Decimal("0.92")


def test_reconciliation(task):
    a = Candidate(Decimal("106.16"), task.field.unit, task.period, task.basis, "doc", 1, "106.16", "A")
    b = replace(a, value=Decimal("43.66"), route="B")
    assert reconcile_routes(task, a, b).status == "conflict"
    assert "LOW_CONFIDENCE" in reconcile_routes(task, None, b).flags
    assert reconcile_routes(task, None, None, page_text="Price [bullet]").status == "not_yet_determined"
    assert reconcile_routes(task, None, None).status == "not_available"


def test_ambiguous_and_invalid(task):
    rows = [["Particulars", "FY26"], ["Revenue", "N.A."]]
    cells = tuple({"row": r, "col": c, "text": v}
                  for r, row in enumerate(rows) for c, v in enumerate(row))
    table = RawTable(1, cells, ("Revenue",), tuple(rows[0]), "lines", Decimal(1))
    reasons = []
    assert route_a_extract(task, [table], reasons=reasons) is None
    assert "unparseable_cell" in reasons
    assert route_a_extract(task, [table, table], reasons=reasons) is None
    assert "ambiguous_label" in reasons


def test_confidence_and_quotes():
    assert score_confidence(True, True) == Decimal("0.98")
    assert score_confidence(True, ocr_used=True) == Decimal("0.60")
    assert score_confidence(True, source_rank=1) == Decimal("0.87")
    assert verify_excerpt_in_page("Revenue  3626.48", "revenue 3626.48")
    assert not verify_excerpt_in_page("Revenue 3626.49", "Revenue 3626.48")
    assert not verify_excerpt_in_page("", "anything")


def test_issue_checks():
    assert check_share_capital(57282100, 0, 57282100)
    assert check_offer_categories(100, [50, 15, 35])
    assert not check_offer_categories(100, [50, 15, 34])
    assert check_offer_categories(100, [None]) is None
