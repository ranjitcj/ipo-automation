import re

from app.core.numeric import parse_indian_number, NIL
from app.core.exceptions import InvalidNumber, PlaceholderValue
from app.modules.extraction.models import Candidate, ExtractionTask
from app.modules.extraction.route_a import label_score, period_matches

_NUMBER = re.compile(r"(?<![\w.])[(-]?\d[\d,]*(?:\.\d+)?\)?")
_PERIOD = re.compile(r"\b(?:FY\s*(?:20)?\d{2}|[1-9]\s*M\s*[A-Za-z]{3,9}[- ]\d{2,4})\b", re.I)


def _text_hits(task, text, number):
    lines = text.splitlines()
    hits = []
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue
        # Split the label from the first numeric token.
        first = _NUMBER.search(stripped)
        label = stripped[:first.start()].strip() if first else stripped
        end = idx
        if label_score(task, label) < 0.94 and not first and idx + 1 < len(lines):
            next_line = lines[idx + 1].strip()
            first = _NUMBER.search(next_line)
            if first:
                label = (label + " " + next_line[:first.start()]).strip()
                end = idx + 1
        if label_score(task, label) < 0.94:
            continue
        header = []
        for prev in reversed(lines[max(0, idx - 12):idx]):
            periods = _PERIOD.findall(prev)
            if len(periods) >= 2:
                header = periods
                break
        indices = [i for i, h in enumerate(header) if period_matches(h, task.period)]
        if len(indices) != 1:
            continue
        rest = stripped[first.start():] if first and end == idx else (
            lines[end].strip()[first.start():] if first else "")
        if not rest and end + 1 < len(lines):
            rest = lines[end + 1].strip()
        nums = _NUMBER.findall(rest)
        if len(nums) < len(header) and end + 1 < len(lines):
            continuation = lines[end + 1].strip()
            if re.fullmatch(r"[\d,.()\-\s]+", continuation):
                nums += _NUMBER.findall(continuation)
        if len(nums) == len(header):
            hits.append((number, label, nums[indices[0]], "text"))
    return hits


def route_b_independent_extract(task: ExtractionTask, pdf_pages, *, reasons=None) -> Candidate | None:
    hits = []
    for page in pdf_pages:
        number = getattr(page, "pdf_page_no", None) or getattr(page, "number", -1) + 1
        if task.page_range and number not in task.page_range:
            continue
        page_hits = []
        if hasattr(page, "find_tables"):
            try:
                for table in page.find_tables().tables:
                    rows = table.extract()
                    if not rows:
                        continue
                    cols = [i for i, h in enumerate(rows[0]) if i and period_matches(h or "", task.period)]
                    if len(cols) != 1:
                        continue
                    for row in rows[1:]:
                        if row and label_score(task, row[0] or "") >= 0.94 and len(row) > cols[0]:
                            page_hits.append((number, row[0], row[cols[0]], "find_tables"))
            except (ValueError, AttributeError):
                pass
        if not page_hits:
            txt = getattr(page, "text", None)
            if txt is None and hasattr(page, "get_text"):
                txt = page.get_text("text", sort=True)
            page_hits = _text_hits(task, txt or "", number)
        hits.extend(page_hits)
    if len(hits) != 1:
        if reasons is not None:
            reasons.append("ambiguous_or_missing_header" if not hits else "ambiguous_label")
        return None
    page, label, raw, method = hits[0]
    try:
        value = parse_indian_number(raw or "")
        if value is NIL:
            return None
    except (InvalidNumber, PlaceholderValue):
        return None
    return Candidate(value, task.field.unit, task.period, task.basis, task.document_id,
                     page, f"{label} | {raw}", "B", method)
