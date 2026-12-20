"""Inventory Tonbo extraction evidence by field and required period."""
from pathlib import Path
import json
import yaml

from .coverage import CATALOGUE

REGISTER = Path(__file__).with_name("applicability.json")
PERIODS = ("FY24", "FY25", "FY26", "3M Jun-26")


def applicability_report(truth, catalogue=CATALOGUE, register=REGISTER, structured_verified=()):
    fields = yaml.safe_load(Path(catalogue).read_text(encoding="utf-8"))["fields"]
    decisions = json.loads(Path(register).read_text(encoding="utf-8"))
    extracted = {f["field_key"]: f for f in fields if f["origin"] == "EXTRACTED"}
    unknown = set(decisions) - set(extracted)
    if unknown:
        raise ValueError("Unknown applicability keys: " + str(sorted(unknown)))
    entries = []
    verified = {(t.field_key, t.period) for t in truth}
    for key, field in sorted(extracted.items()):
        decision = decisions.get(key, {})
        periods = PERIODS if field.get("period_required") else ("N/A",)
        for period in periods:
            state = decision.get("status", "NEEDS_REVIEW")
            if state not in {"NEEDS_REVIEW", "NOT_APPLICABLE", "MANUAL_REVIEW", "PENDING"}:
                raise ValueError("Invalid applicability status for " + key)
            if state != "NEEDS_REVIEW" and not decision.get("reason"):
                raise ValueError("Missing applicability reason for " + key)
            if (key, period) in verified or (key == "current_exposure" and any(k == key for k, _ in verified)):
                state = "VERIFIED"
            if (key, period) in structured_verified:
                state = "VERIFIED"
            entries.append({"field_key": key, "period": period, "criticality": field["criticality"],
                            "status": state, "reason": decision.get("reason", "")})
    counts = {}
    for entry in entries:
        status = entry["status"]
        counts[status] = counts.get(status, 0) + 1
    return {"entries": entries, "counts": counts, "total_slots": len(entries),
            "verified_slots": counts.get("VERIFIED", 0),
            "unresolved_slots": sum(counts.get(s, 0) for s in ("NEEDS_REVIEW", "PENDING", "MANUAL_REVIEW"))}
