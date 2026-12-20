"""Render anchor allocations with their evidence status."""
import json
from decimal import Decimal, InvalidOperation

from .common import table, item_rows


def structured_anchor_rows(fields):
    """Use cited structured extraction when the legacy anchor panel is empty."""
    candidates = [r for r in fields if r.get("field_key") == "anchor_category_allotted_shares"
                  and r.get("status") in {"verified", "overridden", "extracted_unverified"}
                  and isinstance(r.get("value"), str)]
    for r in sorted(candidates, key=lambda x: x["status"] in {"verified", "overridden"}, reverse=True):
        try:
            value = json.loads(r["value"])
            shares = {k: Decimal(str(v)) for k, v in value["shares"].items()}
            total = Decimal(str(value["total_shares"]))
            if total <= 0 or any(v < 0 for v in shares.values()) or sum(shares.values()) != total:
                continue
            return [dict(category=k.replace("_", " "), investors=None, schemes=None,
                         shares=v, percent=(v * 100 / total).quantize(Decimal(".01")),
                         status=r["status"], source=str(r.get("document_id")) + " p." + str(r.get("page")))
                    for k, v in shares.items()]
        except (ValueError, TypeError, KeyError, InvalidOperation):
            continue
    return []


def write_anchor(ws, rows, fields=()):
    rows = list(rows) or structured_anchor_rows(fields)
    table(ws, ["category", "investors", "schemes", "shares", "percent", "status", "source"],
          item_rows(rows, ["category", "investors", "schemes", "shares", "percent", "status", "source"]))
    for field in fields:
        if field.get("field_key") != "top_n_anchor_allocation_value" or not isinstance(field.get("value"), str):
            continue
        if field.get("status") not in {"verified", "overridden", "extracted_unverified"}:
            continue
        try:
            allocations = json.loads(field["value"])["allocations"]
            ws.append([])
            ws.append(["Top N", "Amount (INR crore)", "Shares", "Status", "Source"])
            for n, entry in sorted(allocations.items(), key=lambda item: int(item[0])):
                ws.append([int(n), float(entry["amount_inr_crore"]), int(entry["shares"]),
                           field["status"], str(field.get("document_id")) + " p." + str(field.get("page"))])
            break
        except (ValueError, TypeError, KeyError):
            continue
