import pymupdf
import pdfplumber
from openpyxl import Workbook, load_workbook
from pathlib import Path
import zipfile

p = Path("_table_probe.pdf")
doc = pymupdf.open()
page = doc.new_page()
x0, y0, cw, rh = 72, 72, 160, 24
rows = [
    ["Particulars", "FY2024", "FY2025"],
    ["Revenue from Operations", "1234.50", "1456.70"],
    ["Other Income", "10.00", "12.00"],
]
for r, row in enumerate(rows):
    for c, val in enumerate(row):
        x = x0 + c * cw
        y = y0 + r * rh
        page.draw_rect(pymupdf.Rect(x, y, x + cw, y + rh))
        page.insert_text((x + 4, y + 16), val, fontsize=8)
y1 = 280
ragged = [
    ["Item", "Amount"],
    ["Fees", "12"],
    ["Misc", "see note"],
]
for r, row in enumerate(ragged):
    for c, val in enumerate(row):
        x = x0 + c * cw
        y = y1 + r * rh
        page.draw_rect(pymupdf.Rect(x, y, x + cw, y + rh))
        page.insert_text((x + 4, y + 16), val, fontsize=9)
doc.save(p)
doc.close()
with pdfplumber.open(p) as pdf:
    pg = pdf.pages[0]
    for name, settings in {
        "lines": {"vertical_strategy": "lines", "horizontal_strategy": "lines"},
        "text": {"vertical_strategy": "text", "horizontal_strategy": "text"},
    }.items():
        tables = pg.find_tables(settings)
        print(name, len(tables))
        for t in tables:
            print(t.extract())

text_only = Path("_text_only.pdf")
doc = pymupdf.open()
page = doc.new_page()
page.insert_text((72, 72), "Narrative only. No table on this page at all.")
doc.save(text_only)
doc.close()
with pdfplumber.open(text_only) as pdf:
    pg = pdf.pages[0]
    print("text page lines", len(pg.find_tables({"vertical_strategy": "lines", "horizontal_strategy": "lines"})))
    print("text page text", len(pg.find_tables({"vertical_strategy": "text", "horizontal_strategy": "text"})))

wb = Workbook()
ws = wb.active
ws.title = "IPO Summary"
ws["B41"] = "=B39*B40"
ws["B39"] = 63.1
ws["B40"] = 63.546
path = Path("_formula.xlsx")
wb.save(path)
wb.close()
with zipfile.ZipFile(path) as z:
    name = [n for n in z.namelist() if n.startswith("xl/worksheets/")][0]
    xml = z.read(name).decode("utf-8")
print(xml[xml.find("B41") - 80 : xml.find("B41") + 180])
