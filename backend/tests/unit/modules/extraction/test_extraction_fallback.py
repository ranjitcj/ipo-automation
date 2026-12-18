from decimal import Decimal
from types import SimpleNamespace

from app.modules.calculation.field_catalogue import FieldCatalogEntry
from app.modules.extraction.models import ExtractionTask
from app.modules.extraction.route_b_text import route_b_independent_extract
from app.modules.extraction.measurement import measure_accuracy


def test_wrapped_text_and_ambiguous_header():
    field = FieldCatalogEntry("revenue_from_operations", "Revenue from operations", "financial",
                              "INR million", "EXTRACTED", "CRITICAL")
    task = ExtractionTask(field, "doc", (1,), period="FY26")
    page = SimpleNamespace(pdf_page_no=1, text="Particulars FY2026 FY2025\nRevenue from\noperations 3626.48 4690.80")
    result = route_b_independent_extract(task, [page])
    assert result.value == Decimal("3626.48")
    assert result.sub_method == "text"
    page.text = "Revenue from operations 3626.48 4690.80"
    assert route_b_independent_extract(task, [page]) is None


def test_no_ground_truth_means_no_accuracy_claim():
    assert measure_accuracy([], []).accuracy is None
