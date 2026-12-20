"""Recoverable document and generation failures."""
from types import SimpleNamespace

import pytest
from app.core.exceptions import ExtractionError
from app.modules.parsing.pdf_text import extract_page_texts
from app.modules.generation.note.narrative import generate_narrative
from app.modules.generation.note.sections import Fact, SectionPlan, SectionPayload
from app.modules.extraction.gaps import evidence_gap_warnings


def test_unreadable_pdf_reports_unreadable(tmp_path):
    path = tmp_path / "invalid.pdf"
    path.write_text("This file contains no PDF pages.", encoding="utf-8")
    with pytest.raises(ExtractionError) as error:
        extract_page_texts(SimpleNamespace(storage_path=str(path)))
    assert error.value.details["unreadable"] is True


def test_narrative_outage_preserves_sourced_facts():
    plan = SectionPlan("financials", "Financials", "financials", True, "", True)
    payload = SectionPayload(plan, (Fact("Revenue", 100, "INR crore", "FY26",
                                          "RHP p.2", "FACT", "Revenue 100 crore"),))
    def unavailable(_):
        raise TimeoutError("Provider unavailable")
    result = generate_narrative(payload, client=unavailable)
    assert result.tag == "LOW_CONFIDENCE" and not result.text
    assert payload.facts[0].value == 100


def test_missing_snapshot_remains_unavailable():
    assert evidence_gap_warnings("subscription_multiple", None, "not_available")[0][0] == "STALE_DATA"
