from docx import Document
from .template import TemplateError

def render_signoff_blocks(document, regime="MAINBOARD"):
    document.add_heading("Sign-off", level=1)
    document.add_paragraph("SME IPO Committee" if regime.upper()=="SME" else
        "IPO Committee recommends to CFO. In the absence of CFO, any two IC members.")
    for title in ("Proposed By","Checked By (TMO / Market Risk)","Approved By"):
        table=document.add_table(rows=2, cols=2)
        table.style="Table Grid"
        table.cell(0,0).text=title
        table.cell(0,1).text="Signature / date"
        table.cell(1,0).text=""
        table.cell(1,1).text=""

def render_docx(note, path):
    if getattr(note, "report_data", None) is not None:
        from .approval_memo import render_approval_memo
        return render_approval_memo(note, path)
    doc=Document()
    doc.add_heading("Investment Committee Note",0)
    doc.add_paragraph("To: Investment Committee")
    doc.add_paragraph("From: IPO Review Team")
    doc.add_paragraph("Subject: IPO appraisal")
    doc.add_paragraph("Draft | FACT: sourced fact | CALC: calculated | AI: generated narrative | REVIEWER: correction")
    for payload, narrative in note.sections:
        doc.add_heading(payload.plan.title,level=1)
        if payload.reason:
            doc.add_paragraph(payload.reason)
        if payload.plan.binding == "recommendation":
            doc.add_paragraph("Recommendation: ____________________")
            continue
        for fact in payload.facts:
            doc.add_paragraph(f"{fact.tag} | {fact.label}: {fact.value} {fact.unit} {fact.period} [{fact.source}]")
            if fact.excerpt:
                doc.add_paragraph("Source excerpt: " + fact.excerpt, style="Caption")
        if narrative and narrative.text:
            doc.add_paragraph(f"{narrative.tag} | {narrative.text}")
    from app.modules.workflow.regulatory import REGULATORY_MESSAGE
    doc.add_heading("External regulatory compliance", level=1)
    doc.add_paragraph(REGULATORY_MESSAGE)
    render_signoff_blocks(doc,note.regime)
    doc.save(path)
