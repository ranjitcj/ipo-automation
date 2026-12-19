from app.modules.generation.excel.styles import style_cell

def get(case, key, default=None):
    return case.get(key, default) if isinstance(case, dict) else getattr(case, key, default)

def table(ws, headers, rows):
    ws.append(headers)
    for c in ws[1]:
        style_cell(c, "header")
    for row in rows:
        from datetime import datetime, date
        def safe(v):
            if isinstance(v, (dict, list, tuple)):
                import json
                return json.dumps(v, default=str, ensure_ascii=False)
            if isinstance(v, (datetime, date)):
                return v.isoformat()
            return v
        ws.append([safe(v) for v in row])
        for c in ws[ws.max_row]:
            style_cell(c, "unavailable" if c.value is None else "fact")

def item_rows(items, keys):
    return ([get(item, key) for key in keys] for item in items)
