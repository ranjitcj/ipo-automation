from .common import table, get
def write_valuation_and_sensitivity(ws, rows):
    table(ws,["Price","Market cap","P/E FY26","Interim P/E","Retrieved","Freshness"],
          ([get(r,"price"),get(r,"market_cap"),get(r,"pe_fy26"),"Not meaningful",
            get(r,"retrieved_at"),"STALE" if get(r,"stale") else get(r,"status","Unverified")] for r in rows))
