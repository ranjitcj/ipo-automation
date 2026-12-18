"""Measure exact cited extraction against independently verified ground truth."""
from dataclasses import dataclass


@dataclass(frozen=True)
class AccuracyReport:
    expected: int
    correct: int
    missing: int
    mismatched: int
    accuracy: float | None


def measure_accuracy(records, ground_truth, *, document_files=None):
    """Compare value, printed unit, period and PDF page for each verified entry."""
    document_files = document_files or {}
    index = {}
    for record in records:
        key = (record.task.field.field_key, record.task.period)
        index.setdefault(key, []).append(record)
    correct = missing = mismatched = 0
    for truth in ground_truth:
        matches = index.get((truth.field_key, truth.period), [])
        if not matches or all(r.value is None for r in matches):
            missing += 1
            continue
        if any(r.value == truth.value and r.unit == truth.unit and r.source is not None
               and r.source.page_no == truth.page
               and document_files.get(r.source.document_id, r.source.document_id) == truth.file
               for r in matches):
            correct += 1
        else:
            mismatched += 1
    total = correct + missing + mismatched
    return AccuracyReport(total, correct, missing, mismatched, correct / total if total else None)
