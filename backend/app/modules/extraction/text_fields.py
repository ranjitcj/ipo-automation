"""Extract explicitly labelled text values from indexed source pages."""
import re
from app.modules.extraction.models import Candidate
from app.modules.extraction.route_a import normalise_label


def extract_text_field(task, pages):
    names = {normalise_label(s) for s in (task.field.label, task.field.field_key, *task.field.aliases)}
    hits = []
    for page in pages:
        for line in page.text.splitlines():
            parts = re.split(r"\s*[:|]\s*", line.strip(), maxsplit=1)
            if len(parts) != 2 or normalise_label(parts[0]) not in names:
                continue
            value = parts[1].strip()
            if not value or value.casefold() in {"n.a.", "n/a"}:
                continue
            from app.core.numeric import is_placeholder
            if is_placeholder(value):
                continue
            hits.append(Candidate(value, task.field.unit, task.period, task.basis,
                                  task.document_id, page.pdf_page_no, line.strip(), "A", "labelled_text"))
    return hits[0] if len(hits) == 1 else None
