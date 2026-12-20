"""Trace material note facts and extracted workbook rows to evidence."""
import re


def untraced_material_facts(facts):
    return [f for f in facts if f.tag in {"FACT", "CALC", "REVIEWER"} and
            (not f.source or not re.search(r"p\.\s*\d+", f.source)
             or not getattr(f, "excerpt", "").strip())]


def untraced_workbook_rows(rows):
    return [r for r in rows if r.get("status") in {"verified", "overridden"}
            and r.get("value") is not None and
            not (r.get("document_id") and r.get("page") and str(r.get("excerpt") or "").strip())]
