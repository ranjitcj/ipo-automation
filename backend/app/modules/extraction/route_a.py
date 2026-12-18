import re
from difflib import SequenceMatcher

from app.core.numeric import parse_indian_number, NIL
from app.core.exceptions import InvalidNumber, PlaceholderValue
from app.modules.extraction.models import Candidate, ExtractionTask


def normalise_label(value: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", value.casefold()))


def label_score(task, label):
    target = normalise_label(label)
    names = [normalise_label(x) for x in (task.field.label, task.field.field_key, *task.field.aliases)]
    return max((SequenceMatcher(None, target, n).ratio() for n in names if n), default=0)


def period_matches(header, period):
    if not period:
        return True
    h = normalise_label(header).replace(" ", "")
    p = normalise_label(period).replace(" ", "")
    if h == p:
        return True
    year = re.fullmatch(r"fy(?:20)?(\d{2})", p)
    return bool(year and h in (f"fy20{year[1]}", f"fy{year[1]}", f"31march20{year[1]}"))


def route_a_extract(task: ExtractionTask, tables, *, reasons=None) -> Candidate | None:
    hits = []
    for table in tables:
        if task.page_range and table.page_no not in task.page_range:
            continue
        cells = table.cells
        rows = {}
        for cell in cells:
            rows.setdefault(cell["row"], {})[cell["col"]] = cell
        headers = table.column_headers
        columns = [i for i, h in enumerate(headers) if i > 0 and period_matches(h, task.period)]
        if len(columns) != 1:
            continue
        for row in rows.values():
            label = row.get(0, {}).get("text", "")
            score = label_score(task, label)
            if score >= 0.94:
                hits.append((score, table.page_no, label, row.get(columns[0], {})))
    if not hits:
        return None
    best = max(h[0] for h in hits)
    hits = [h for h in hits if h[0] == best]
    if len(hits) != 1:
        if reasons is not None:
            reasons.append("ambiguous_label")
        return None
    _, page, label, cell = hits[0]
    raw = str(cell.get("text", ""))
    try:
        value = parse_indian_number(raw)
        if value is NIL:
            return None
    except (InvalidNumber, PlaceholderValue):
        if reasons is not None:
            reasons.append("unparseable_cell")
        return None
    return Candidate(value, task.field.unit, task.period, task.basis, task.document_id,
                     page, f"{label} | {raw}", "A", "table", cell.get("bbox"))
