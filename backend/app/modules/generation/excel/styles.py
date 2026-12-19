from openpyxl.styles import Font, PatternFill
from openpyxl.comments import Comment

COLORS = {"fact": "DDEBF7", "calculation": "E2F0D9", "reviewer": "FFF2CC",
          "unavailable": "FCE4D6", "header": "17365D", "text": "E4DFEC"}

def style_cell(cell, kind="fact", citation=None):
    cell.fill = PatternFill("solid", fgColor=COLORS[kind])
    if kind == "header":
        cell.font = Font(bold=True, color="FFFFFF")
    if citation:
        cell.comment = Comment(str(citation), "Source")
    return cell

def finish_sheet(ws):
    ws.freeze_panes = "B2"
    ws.sheet_view.showGridLines = False
    for column in ws.columns:
        cells = list(column)
        if cells:
            ws.column_dimensions[cells[0].column_letter].width = min(65, max(15,
                max((len(str(c.value or "")) for c in cells if c.data_type != "f"), default=0) + 2))
