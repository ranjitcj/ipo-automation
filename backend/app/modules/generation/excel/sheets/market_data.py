"""Show market observations separately from policy assumptions."""
from .common import table


def write_market_data(ws, fields):
    selected = [r for r in fields if r.get("field_key") in
                {"subscription_multiple", "gmp_per_share"}]
    table(ws, ["Field", "Value", "Unit", "Evidence status", "Document", "Page",
               "Retrieved at", "Source excerpt"],
          ([r.get("field_key"), r.get("value"), r.get("unit"), r.get("status"),
            r.get("document_id"), r.get("page"), r.get("retrieved_at"), r.get("excerpt")]
           for r in selected))
    ws.column_dimensions["H"].width = 65
