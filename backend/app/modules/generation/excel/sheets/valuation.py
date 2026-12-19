from .common import table, get

def write_valuation(ws, rows):
    table(ws, ["Metric","Period","System","Reference","Difference","Status","System sources","Reference sources"],
          ([get(r,"metric"),get(r,"period_label",get(r,"period")),
            get(r,"system_value",get(r,"system")),get(r,"reference_value",get(r,"reference")),
            get(r,"difference"),get(r,"status"),get(r,"system_refs"),get(r,"reference_refs")] for r in rows))
