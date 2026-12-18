import json
from decimal import Decimal

from app.modules.calculation.field_catalogue import FieldCatalogEntry
from app.modules.extraction.models import ExtractionTask
from app.modules.extraction.route_b import route_b_extract


def test_llm_guard_and_retry():
    field = FieldCatalogEntry("revenue", "Revenue", "financial", "INR million", "EXTRACTED", "CRITICAL")
    task = ExtractionTask(field, "doc", (2,), period="FY26")
    pages = [(2, "Revenue was 3626.48 INR million.")]
    good = dict(value="3626.48", unit="INR million", period="FY26",
                basis="consolidated", page=2, excerpt="Revenue was 3626.48 INR million.")
    calls = []
    def client(**kwargs):
        calls.append(kwargs)
        return "invalid" if len(calls) == 1 else json.dumps(good)
    assert route_b_extract(task, pages, llm_enabled=True, client=client, document_type="POLICY") is None
    result = route_b_extract(task, pages, llm_enabled=True, client=client, document_type="RHP")
    assert result.value == Decimal("3626.48")
    assert len(calls) == 2
    good["excerpt"] = "Revenue was 3626.49 INR million."
    assert route_b_extract(task, pages, llm_enabled=True, client=client, document_type="RHP") is None
