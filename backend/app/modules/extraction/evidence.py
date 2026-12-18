"""Identify explicitly printed units and reporting basis without conversion."""
import re
from dataclasses import replace


def printed_unit(text, default):
    if default.startswith("INR"):
        patterns = (
            (r"\b(?:inr|rs\.?|rupees|₹)\s*(?:in\s*)?million\b", "INR million"),
            (r"\b(?:inr|rs\.?|rupees|₹)\s*(?:in\s*)?crores?\b", "INR crore"),
            (r"\b(?:inr|rs\.?|rupees|₹)\s*(?:in\s*)?lakhs?\b", "INR lakh"),
            (r"\b(?:inr|rs\.?|rupees|₹)\s*(?:in\s*)?thousands?\b", "INR thousand"),
        )
        found = {unit for pattern, unit in patterns if re.search(pattern, text, re.I)}
        return found.pop() if len(found) == 1 else None
    return default


def page_task(task, text):
    unit = printed_unit(text, task.field.unit)
    if unit is None:
        return None
    if task.field.basis_required:
        consolidated = bool(re.search(r"\bconsolidated\b", text, re.I))
        standalone = bool(re.search(r"\bstandalone\b", text, re.I))
        if standalone and not consolidated:
            return None
        if not consolidated and task.basis == "consolidated":
            return None
    return replace(task, field=replace(task.field, unit=unit))
