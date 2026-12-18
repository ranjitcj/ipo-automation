import re
from decimal import Decimal

from app.core.numeric import is_placeholder
from app.modules.extraction.confidence import score_confidence
from app.modules.extraction.models import Candidate, ExtractionTask, ExtractedFieldRecord


def reconcile_routes(task: ExtractionTask, cand_a: Candidate | None,
                     cand_b: Candidate | None, *, page_text: str = "",
                     arithmetic_ok: bool | None = None, ocr_used: bool = False) -> ExtractedFieldRecord:
    candidates = tuple(c for c in (cand_a, cand_b) if c is not None)
    if len(candidates) == 2:
        a, b = candidates
        equal = (a.value, a.unit, a.period, a.basis) == (b.value, b.unit, b.period, b.basis)
        if not equal or arithmetic_ok is False:
            return ExtractedFieldRecord(task, None, task.field.unit, score_confidence(False),
                                        "conflict", candidates, ("CONFLICT",))
        return ExtractedFieldRecord(task, a.value, a.unit,
                                    score_confidence(True, arithmetic_ok, ocr_used=ocr_used),
                                    "extracted_unverified", candidates, source=a)
    if candidates:
        c = candidates[0]
        return ExtractedFieldRecord(task, c.value, c.unit, score_confidence(None, ocr_used=ocr_used),
                                    "extracted_unverified", candidates, ("LOW_CONFIDENCE",), c)
    if any(is_placeholder(s) for s in re.findall(r"\[[^\]]{1,12}\]", page_text)):
        return ExtractedFieldRecord(task, None, task.field.unit, Decimal("0"), "not_yet_determined", ())
    return ExtractedFieldRecord(task, None, task.field.unit, Decimal("0"), "not_available", (),
                                ("MISSING_FIELD",))
