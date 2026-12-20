"""Investment approval memo layout, with concise source references."""
from datetime import date
from decimal import Decimal
import json
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from .report_data import annotated, format_value, periods_for, combine_ratio, MemoFact

def shade(cell, color):
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), color)
    cell._tc.get_or_add_tcPr().append(shd)

def table(doc, rows, headers=None, widths=None):
    rows = list(rows)
    if not rows and not headers:
        return
    count = len(headers) if headers else len(rows[0])
    t = doc.add_table(rows=0, cols=count)
    t.style = "Table Grid"
    t.autofit = widths is None
    if widths:
        for col, width in zip(t.columns, widths):
            col.width = Inches(width)
    if headers:
        row = t.add_row()
        row._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
        for c, text in zip(row.cells, headers):
            c.text = str(text)
            shade(c, "E6EDF5")
            for run in c.paragraphs[0].runs: run.bold = True
    for values in rows:
        cells = t.add_row().cells
        for cell, value in zip(cells, values):
            cell.text = str(value)
            for p in cell.paragraphs:
                p.paragraph_format.space_after = Pt(2)
    if widths:
        for row in t.rows:
            for cell, width in zip(row.cells, widths):
                cell.width = Inches(width)
    return t

def page_number(paragraph):
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    paragraph._p.append(field)

def simple_key(key):
    for prefix in ("mainboard_", "sme_"):
        if key.startswith(prefix): key = key[len(prefix):]
    return key.replace("_", " ").capitalize()

def numeric(fact, crore=False):
    if not fact:
        return "Not available"
    value, unit = fact.value, fact.unit
    if not isinstance(value, Decimal):
        return str(value) + ("" if fact.reviewed else " *")
    if crore and unit.lower() in ("inr million", "inr mn"):
        value /= 10
    return f"{value:,.2f}" + ("" if fact.reviewed else " *")

def policy_presentation(row, policy_confirmed=None):
    """Render persisted calculation details for a committee reader."""
    d = row.details_json or {}
    status = row.status.replace("_", " ").title()
    if policy_confirmed is False and row.status in {"PASS", "FAIL", "CONDITIONAL"}:
        status = "Provisional · policy confirmation required"
    if d.get("policy_label") or d.get("evidence_pending"):
        status = "Blocked · review required" if row.status == "BLOCKED" else "Provisional · review required"
    def money(key):
        try:
            return f"{Decimal(str(d[key])):,.2f}"
        except (KeyError, ValueError, ArithmeticError):
            return None
    parts = []
    if money("limit_amount") is not None:
        parts.append("Limit " + money("limit_amount") + " crore")
        if money("base_amount") is not None and money("limit_percent") is not None:
            parts.append(money("limit_percent") + "% of " + money("base_amount") + " crore")
    if money("envelope") is not None:
        parts.append("Annual envelope " + money("envelope") + " crore")
    for key, label in (("before", "Used before"), ("after", "Used after")):
        if money(key) is not None:
            parts.append(label + " " + money(key) + " crore")
    for key, label in (("floor_market_cap", "Floor market cap"), ("cap_market_cap", "Cap market cap")):
        if money(key) is not None:
            parts.append(label + " " + money(key) + " crore")
    if money("current_exposure") is not None:
        parts.append("Existing " + money("current_exposure") + " crore")
    if money("proposed_amount") is not None:
        parts.append("Amount under review " + money("proposed_amount") + " crore")
    if money("total_exposure") is not None:
        parts.append("Combined " + money("total_exposure") + " crore")
    if money("headroom") is not None:
        parts.append("Headroom " + money("headroom") + " crore")
    if not parts:
        import re
        reason = re.sub(r"Decimal\('([^']*)'\)", r"\1", row.reason or "")
        reason = re.sub(r"\b[a-z]+(?:_[a-z0-9]+)+\b", lambda m: m.group().replace("_", " "), reason)
        parts = [reason or "Evidence required"]
    if d.get("evidence_pending"):
        parts.append("Verify " + str(d["evidence_pending"]).replace("_", " "))
    if d.get("policy_label") or policy_confirmed is False:
        parts.append("Policy version unverified")
    return "; ".join(parts), status


def policy_threshold(row):
    details = row.details_json or {}
    if details.get("limit_percent") is not None:
        return str(details["limit_percent"]) + "% of " + str(details.get("base_key", "policy base")).replace("_", " ")
    value = row.threshold_text or "See policy clause"
    if "reviewer_input:" in value:
        return "Approved annual envelope"
    return value


def render_approval_memo(note, path):
    from .assessment import anchor_assessment, indicative_offers, financial_risks, memo_coverage
    data = note.report_data
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Inches(.75)
    section.bottom_margin = Inches(.7)
    section.left_margin = section.right_margin = Inches(.75)
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10)
    normal.paragraph_format.space_after = Pt(5)
    for name in ("Heading 1", "Heading 2"):
        doc.styles[name].font.name = "Calibri"
        doc.styles[name].font.color.rgb = RGBColor.from_string("1D3655")
    header = section.header.paragraphs[0]
    header.text = "INVESTMENT APPROVAL NOTE  |  DRAFT  |  VERSION " + str(note.version_no)
    header.runs[0].font.size = Pt(9)
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    footer.add_run("Page ")
    page_number(footer)
    doc.add_heading("Investment Approval Note", 0)
    date_text = date.today().strftime("%d %B %Y")
    transaction = data.inputs.get("transaction_review")
    subject = {"RETROSPECTIVE": "Retrospective IPO appraisal of ", "POST_LISTING_HOLDING": "Post-listing holding review of "}.get(
        transaction.get("purpose") if isinstance(transaction, dict) else None, "IPO appraisal of ")
    table(doc, [("Prepared", date_text), ("To", "Investment Committee"),
        ("From", "Treasury Front Office"), ("Subject", subject + data.name)], widths=(1.3, 5.7))
    doc.add_paragraph("Draft for human review. * indicates extracted information awaiting verification. "
                      "Source references appear in the source register.")
    def val(key, crore=False):
        if (key, "N/A") in data.blocked:
            return "Conflicting sources require reviewer resolution"
        return annotated(data.get(key), crore=crore)
    from .assessment import indicative_offers
    offer = indicative_offers(data)
    def offer_value(side):
        if not offer:
            return val(side + "_amount" if side == "ofs" else "total_issue_size", True)
        values = offer["values"]
        return ("Indicative " + f'{values["floor"]:,.3f}–{values["cap"]:,.3f}' +
                " INR crore [" + "; ".join(offer["refs"]) + "]")
    def band():
        lo, hi = data.get("price_band_floor"), data.get("price_band_cap")
        return ("Floor: " + annotated(lo) + " | Cap: " + annotated(hi)) if lo and hi else val("issue_price")
    def ai_draft(section):
        row = (note.ai_sections or {}).get(section)
        if isinstance(row, dict):
            doc.add_paragraph("AI draft for review: " + row["text"] + " [" +
                              "; ".join(row["refs"]) + "] · Model " + row["model"])
    doc.add_heading("Executive summary", 1)
    ai_draft("executive_summary")
    if (note.ai_sections or {}).get("_status"):
        doc.add_paragraph(note.ai_sections["_status"])
    year = next((p for p in reversed(periods_for(data)) if p.startswith("FY")), None)
    revenue = data.get("revenue_from_operations", year) if year else None
    pat = data.get("profit_after_tax", year) if year else None
    if revenue and pat:
        doc.add_paragraph("The IPO appraisal for " + data.name + " records " + year +
            ", revenue from operations was " + annotated(revenue, crore=True) +
            " and profit after tax was " + annotated(pat, crore=True) +
            ". The proposed investment and policy exceptions require authorised review.")
    else:
        doc.add_paragraph("The IPO appraisal for " + data.name +
            " remains subject to verification of financial information and authorised review.")
    offers = offer
    if offers:
        amounts = offers["values"]
        doc.add_paragraph("Indicative OFS and total issue size: INR " + f'{amounts["floor"]:,.6f}' +
            "–" + f'{amounts["cap"]:,.6f}' + " crore, assuming full subscription and employee discount. "
            "Final proceeds require the prospectus. Sources: " + "; ".join(offers["refs"]))
    table(doc, [
        ("Issuer", annotated(data.identity) if data.identity else data.name + " (case name; unverified)"),
        ("Sector / industry", annotated(data.sector) if data.sector else "Pending source review"),
        ("Business", ("Operates in " + str(data.sector.value).lower() + ". " +
                      "; ".join(data.sector.refs) + " (source classification; unverified)") if data.sector else "Pending source review"),
        ("Promoters", val("promoters")),
        ("Present issue", "Structure: " + val("issue_type") + "\nFresh issue: " + val("fresh_issue_amount", True) +
         "\nOffer for sale: " + offer_value("ofs") + "\nTotal issue: " + offer_value("total")),
        ("Price band", band()), ("Lot size", val("lot_size")), ("Issue dates", val("issue_dates")),
        ("Lead managers", val("lead_managers")), ("Registrar", val("registrar")),
        ("EPS (latest full year)", annotated(data.get("rhp_diluted_eps", latest_fy)) if (latest_fy := next(
            (p for p in reversed(periods_for(data)) if p.startswith("FY")), "N/A")) else "Pending source review")
    ], widths=(1.8, 5.2))
    transaction = data.inputs.get("transaction_review")
    doc.add_heading("Transaction context", 2)
    if isinstance(transaction, dict):
        doc.add_paragraph(str(transaction.get("purpose", "Purpose pending")).replace("_", " ").title() + " · " + str(transaction.get("reason", "Reason pending")))
    else:
        doc.add_paragraph("Transaction purpose requires reviewer clarification. Compare the issue dates with the appraisal date before proceeding.")
    doc.add_paragraph("Appraisal date: " + date.today().isoformat() + ". Issue dates: " + val("issue_dates"))
    doc.add_heading("Promoter and director background", 1)
    table(doc, [("Promoter holdings", val("promoter_holding_shares")),
                ("Promoters", val("promoters")), ("Board", val("board_of_directors"))])
    governance = data.governance
    if governance.get("directors"):
        source = data.sources[governance["document_id"]][0]
        table(doc, [(d["name"], d["role"], "Promoter" if d["promoter"] else "Director",
                     source + " p." + str(d["page"])) for d in governance["directors"]],
              ("Director", "Designation", "Role", "Source"), widths=(1.8, 2.7, 1.1, 1.4))
        for director in governance["directors"]:
            details = director["qualifications"] + director["experience"]
            if details:
                doc.add_paragraph(director["name"] + " - " + " ".join(
                    sentence + " [" + source + " p." + str(page) + "]" for sentence, page in details))
        doc.add_paragraph("Governance details are draft RHP disclosures pending reviewer confirmation.")
    else:
        doc.add_paragraph("Board roles, qualifications and experience require source review.")
    if governance.get("offices"):
        source = data.sources[governance["document_id"]][0]
        table(doc, [(label, address + " [" + source + " p.1]") for label, address in governance["offices"].items()],
              ("Office", "Address"), widths=(1.8, 5.2))
    doc.add_heading("Company and industry profile", 1)
    ai_draft("company_profile")
    doc.add_paragraph(("Sector: " + annotated(data.sector)) if data.sector else "Profile pending source review.")
    if "Business summary" in data.profile:
        doc.add_paragraph(annotated(data.profile["Business summary"]))
    if "Footprint" in data.profile:
        doc.add_paragraph(annotated(data.profile["Footprint"]))
    doc.add_heading("Objects of the issue", 1)
    table(doc, [("Fresh issue", val("fresh_issue_amount", True)), ("Offer for sale", val("ofs_amount", True)),
                ("Objects", "Not applicable to fresh-issue proceeds" if data.get("issue_type") and
                 str(data.get("issue_type").value).upper() == "OFS" and data.get("fresh_issue_amount") and
                 data.get("fresh_issue_amount").value == 0 else val("objects_of_the_offer"))])
    if data.get("issue_type") and str(data.get("issue_type").value).upper() == "OFS" and data.get("fresh_issue_amount") and data.get("fresh_issue_amount").value == 0:
        doc.add_paragraph("In an offer for sale, proceeds go to selling shareholders. The company receives no fresh-issue proceeds. Sources: " +
                          "; ".join(dict.fromkeys(data.get("issue_type").refs + data.get("fresh_issue_amount").refs)))
    if data.get("public_offer_shares"):
        doc.add_paragraph("Offered shares: " + annotated(data.get("public_offer_shares")))
    if "Listing benefits" in data.profile:
        doc.add_paragraph("Stated listing benefits: " + annotated(data.profile["Listing benefits"]))
    offers = indicative_offers(data)
    if offers:
        table(doc, [(side.capitalize(), f"{amount:,.6f}" + (" *" if not offers["reviewed"] else ""))
                    for side, amount in offers["values"].items()], ("Indicative scenario", "OFS / total issue (INR crore)"),
              widths=(2.0, 5.0))
        doc.add_paragraph("Pure OFS, assuming full subscription and the stated employee discount. "
                          "Formula: (offer shares × band price − employee shares × discount) / 10,000,000. "
                          "These are calculated scenarios. Sources: " + "; ".join(offers["refs"]))
    else:
        doc.add_paragraph("Indicative issue-size calculation requires complete, compatible offer inputs.")
    doc.add_heading("Competitive strengths and strategies", 1)
    ai_draft("competitive_strengths")
    ai_draft("business_strategy")
    for label in ("Strengths", "Strategy"):
        if label in data.profile:
            doc.add_paragraph(label + " · source excerpt: " + annotated(data.profile[label]))
    full_years = [p for p in periods_for(data) if p.startswith("FY")]
    if len(full_years) >= 2:
        previous, latest = full_years[-2:]
        for label, key in (("Revenue from operations", "revenue_from_operations"), ("Profit after tax", "profit_after_tax")):
            before, after = data.get(key, previous), data.get(key, latest)
            if before and after and isinstance(before.value, Decimal) and isinstance(after.value, Decimal) and before.unit == after.unit:
                doc.add_paragraph(label + " moved from " + annotated(before, crore=True) + " in " + previous +
                    " to " + annotated(after, crore=True) + " in " + latest + ".")
    doc.add_paragraph("Assessment of competitive strengths and strategy remains subject to reviewer confirmation.")
    doc.add_heading("Anchor assessment", 1)
    anchor = anchor_assessment(data)
    if anchor:
        mark = "" if anchor["reviewed"] else " *"
        doc.add_paragraph(f"Total allocated shares: {anchor['total']:,.0f}" + mark)
        table(doc, [(name.replace("_", " ").capitalize(), f"{shares:,.0f}" + mark, f"{pct:.2f}%" + mark)
                    for name, shares, pct in anchor["categories"]],
              ("Investor category", "Shares", "Share of anchor book"), widths=(3.4, 1.6, 2.0))
        if anchor["rankings"]:
            table(doc, [(f"Top {n} allocation rows", f"{shares:,.0f}" + mark, f"{amount:,.2f}" + mark, f"{pct:.2f}%" + mark)
                        for n, shares, amount, pct in anchor["rankings"]],
                  ("Concentration", "Shares", "INR crore", "% of book"), widths=(2.5, 1.4, 1.6, 1.5))
        doc.add_paragraph("Category shares and concentration percentages are calculated from the allocation table. "
                          "Source: " + "; ".join(anchor["refs"]))
    else:
        doc.add_paragraph("Anchor category totals require a complete allocation table that reconciles to the stated total. "
                          "Review the anchor letter and resolve any differences.")
        doc.add_paragraph("Recorded anchor allocation: " + val("total_anchor_allocation_value", True))
    doc.add_heading("Limits and current exposure", 1)
    doc.add_paragraph("Capital-market, internal Mainboard and regulatory equity exposure have different scopes. "
                      "Use the corresponding dated, documented balance for each limit. Tentative pipeline values require confirmation.")
    evidence = data.inputs.get("input_evidence") or {}
    for label, key in (("Capital-market exposure", "current_exposure"),
                       ("Internal Mainboard exposure", "internal_mainboard_exposure"),
                       ("Regulatory equity exposure", "regulatory_equity_exposure")):
        if key in data.inputs:
            record = evidence.get(key, {}) if isinstance(evidence, dict) else {}
            detail = (" · " + str(record.get("source")) + " · as of " + str(record.get("as_of"))) if record else " · evidence pending"
            doc.add_paragraph(label + ": " + str(data.inputs[key]) + " INR crore (reviewer input)" + detail)
    table(doc, [("Capital-market exposure", val("current_exposure", True)),
                ("Paid-up capital and reserves", str(data.inputs.get("paid_up_capital_and_reserves", "Reviewer input required"))),
                ("Annual IPO envelope", str(data.inputs.get("annual_ipo_envelope", "Reviewer input required")))],
          ("Limit / exposure", "Recorded value"))
    doc.add_heading("Proposal", 1)
    table(doc, [("Proposed investment (INR crore)", data.inputs.get("proposed_amount", "Reviewer input required")),
                ("Issue price / band", band()), ("Lot size", val("lot_size")),
                ("Anchor allocation", val("total_anchor_allocation_value", True)),
                ("Expected subscription (reviewer assumption)",
         str(data.inputs["expected_oversubscription_low"]) + "x to " + str(data.inputs["expected_oversubscription_high"]) + "x"
         if data.inputs.get("expected_oversubscription_low") is not None and data.inputs.get("expected_oversubscription_high") is not None
         else "Reviewer input required")],
          ("Particulars", "Amount / status"))
    from .assessment import investment_scenarios, funding_scenario
    scenario = investment_scenarios(data)
    if scenario:
        doc.add_paragraph("Illustrative application at the upper band, rounded down to whole lots. "
            "This is the application amount under review. Sources: " + "; ".join(scenario["refs"]))
        table(doc, [("Proposed amount (INR crore)", f'{scenario["amount"]:,.2f}'),
                    ("Shares applied for", f'{scenario["shares"]:,}'),
                    ("Price per share (INR)", str(scenario["price"])),
                    ("Application amount (INR crore)", f'{scenario["applied"]:,.6f}')],
              ("Application", "Illustrative value"), widths=(3.5, 3.5))
        if scenario["rows"]:
            table(doc, [(str(r["multiple"]) + "x", f'{r["shares"]:,.2f}', f'{r["amount"]:,.2f}')
                        for r in scenario["rows"]], ("Subscription", "Pro-rata shares", "INR crore"),
                  widths=(2, 2.5, 2.5))
            doc.add_paragraph("Pro-rata estimates are illustrative. Actual allotment may differ.")
        else:
            doc.add_paragraph("Documented subscription scenarios are required for allotment estimates.")
    else:
        doc.add_paragraph("Application scenarios require a documented proposal, cap price and lot size.")
    costs = funding_scenario(data.inputs)
    if costs:
        table(doc, [(label, f"{costs[key]:,.4f}") for key, label in (
            ("borrowing", "TREPS borrowing cost"), ("fd_interest", "FD interest"),
            ("current_interest", "Current-account interest"), ("net_cost", "Net funding cost"))],
            ("Funding scenario", "INR crore"), widths=(4, 3))
    else:
        doc.add_paragraph("Funding cost remains pending until rates, placement splits and day counts are documented.")
    historical = data.market_snapshots.get("historical_gmp")
    if historical:
        doc.add_paragraph("Historical IPO Matrix GMP: INR " + str(historical["value"]) +
            " per share. " + historical["excerpt"] + ". Retrieved " + historical["retrieved_at"] +
            ("; reviewed" if historical["reviewed"] else "; verification pending") +
            ". Source: " + "; ".join(historical["ref"]) +
            ". Unofficial and volatile. Do not use as a current listing forecast.")
    from .assessment import listing_scenarios
    listing = listing_scenarios(data)
    if listing:
        doc.add_paragraph("Indicative listing premium INR " + str(listing["premium"]) +
            " per share; implied listing price INR " + str(listing["listing_price"]) +
            ". Snapshot " + listing["timestamp"] + ". Unofficial market indicator. Source: " + "; ".join(listing["refs"]))
        def display_return(value):
            return f"{value:,.2f}" if value is not None else "Pending"
        table(doc, [(str(r["multiple"]) + "x", display_return(r["gross"]), display_return(r["net"]),
                     display_return(r["annual_percent"])) for r in listing["rows"]],
              ("Subscription", "Gross INR cr", "Net INR cr", "Annualised %"), widths=(1.5, 1.8, 1.8, 1.9))
        doc.add_paragraph("Returns are illustrative and depend on allotment, funding assumptions and market price.")
    else:
        doc.add_paragraph("Listing returns require a verified timestamped market snapshot.")
    doc.add_heading("Investment policy guidelines", 1)
    if data.policies:
        from app.modules.workflow.policy_confirmation import policy_is_confirmed
        confirmed = policy_is_confirmed(data.inputs)
        table(doc, [(simple_key(p.rule_id) + "\n" + (p.clause_ref or "Clause pending"),
                     policy_threshold(p), policy_presentation(p, confirmed)[0],
                     policy_presentation(p, confirmed)[1]) for p in data.policies],
              ("Check", "Threshold", "Calculation / evidence", "Review status"), widths=(1.6, 1.1, 2.8, 1.5))
    else:
        doc.add_paragraph("Policy checks pending.")
    rating = data.get("bank_facility_rating")
    outlook = data.get("bank_facility_rating_outlook")
    if rating or outlook:
        doc.add_paragraph("Bank facility rating: " + annotated(rating) + " · Outlook: " + annotated(outlook) +
                          ". Standalone issuer rating and outlook require separate confirmation.")
    from app.modules.policy.preview import limit_previews
    preview = limit_previews(data.regime, data.inputs)
    if preview:
        doc.add_heading("Illustrative exposure calculations", 2)
        doc.add_paragraph("Configured policy transcription and recorded inputs. Confirm both before relying on these figures.")
        def amount(v):
            return f"{v:,.2f}" if v is not None else "Pending"
        table(doc, [(r["rule"], (str(r["percent"]) + "%" if r["percent"] is not None else "Annual envelope"), amount(r["limit"]),
                     amount(r["combined"]), amount(r["headroom"]), r["status"]) for r in preview],
              ("Limit","Rate","Limit cr","Combined cr","Headroom cr","Status"),
              widths=(1.6,.7,1,1,1,1.7))
        evidence = data.inputs.get("input_evidence") or {}
        if isinstance(evidence, dict):
            for key, record in evidence.items():
                if isinstance(record, dict):
                    doc.add_paragraph(key.replace("_", " ").capitalize() + " · " +
                        str(record.get("source", "Source pending")) + " · as of " + str(record.get("as_of", "Pending")))
    doc.add_heading("Deviation and regulatory limits", 1)
    deviations = [p for p in data.policies if p.status == "FAIL"]
    unresolved = [p for p in data.policies if p.status in {"BLOCKED", "MANUAL_REVIEW", "UNVERIFIED", "CONDITIONAL"}]
    if deviations and confirmed:
        doc.add_paragraph("Recorded failed checks: " + ", ".join(simple_key(p.rule_id) for p in deviations) + ". Refer to the policy table for evidence.")
    else:
        doc.add_paragraph("No final deviation conclusion is recorded. Confirm the applicable policy and evidence before determining deviations.")
    if unresolved:
        doc.add_paragraph("Outstanding checks: " + ", ".join(simple_key(p.rule_id) for p in unresolved) + ".")
    from app.modules.workflow.regulatory import REGULATORY_MESSAGE
    doc.add_paragraph(REGULATORY_MESSAGE)
    from .assessment import financial_comparison
    trends = financial_comparison(data)
    if trends:
        doc.add_heading("Financial trend review", 2)
        for label, previous, latest, before, after, change in trends:
            movement = f" ({change:+.2f}% of prior absolute value)" if change is not None else " (percentage change unavailable)"
            doc.add_paragraph(label + ": " + annotated(before, crore=True) + " in " + previous +
                " to " + annotated(after, crore=True) + " in " + latest + movement + ".")
    doc.add_paragraph("Interim results are presented separately and are not directly comparable to a full year.")
    doc.add_heading("Risk factors and management questions", 1)
    risks = financial_risks(data)
    for label, period, fact in risks:
        doc.add_paragraph(label + " in " + period + ": " + annotated(fact, crore=True) +
                          ". Management question: what drove the result and how is it being addressed?")
    full = [p for p in periods_for(data) if p.startswith("FY")]
    if len(full) >= 2:
        for key, label, direction in (("cash_and_cash_equivalents", "Cash", "fell"), ("total_debt", "Debt", "rose")):
            a, b = data.get(key, full[-2]), data.get(key, full[-1])
            if a and b and a.unit == b.unit and isinstance(a.value, Decimal) and isinstance(b.value, Decimal):
                if (direction == "fell" and b.value < a.value) or (direction == "rose" and b.value > a.value):
                    doc.add_paragraph(label + " " + direction + " from " + annotated(a, crore=True) +
                        " to " + annotated(b, crore=True) + ". Review liquidity and financing implications.")
    pending = [("Final offer price", "issue_price"), ("Issuer rating", "issuer_rating"),
               ("Issuer rating outlook", "issuer_rating_outlook")]
    for label, key in pending:
        fact = data.get(key)
        if not fact:
            doc.add_paragraph(label + " requires source confirmation or manual review.")
    for payload, _ in note.sections:
        if payload.plan.binding in ("risks", "questions"):
            for f in payload.facts:
                if f.tag in ("CALC", "QUESTION", "STATUS"):
                    doc.add_paragraph(f.label + ": " + str(f.value) + (" [" + f.source + "]" if f.source else ""))
    if data.regime == "SME":
        doc.add_heading("Lead manager track record", 1)
        doc.add_paragraph(str(data.inputs.get("lead_manager_track_record") or "Reviewer input required."))
        doc.add_heading("Market maker track record", 1)
        doc.add_paragraph(str(data.inputs.get("market_maker_track_record") or "Reviewer input required."))
    doc.add_heading("Recommendation", 1)
    recommendation = data.inputs.get("reviewer_recommendation")
    if isinstance(recommendation, dict):
        doc.add_paragraph("Reviewer recommendation: " + recommendation["outcome"].replace("_", " "))
        doc.add_paragraph("Rationale: " + recommendation["rationale"])
        for key, label in (("quantity", "Proposed shares"), ("max_price", "Maximum price per share"),
                           ("conditions", "Conditions"), ("stop_loss", "Stop-loss proposal")):
            doc.add_paragraph(label + ": " + str(recommendation.get(key) or "Reviewer input required"))
    else:
        doc.add_paragraph("Recommendation, quantity, maximum price, conditions and stop-loss proposal require reviewer input.")
    doc.add_paragraph("The investment decision requires authorised sign-off.")
    doc.add_heading("Sign-off", 1)
    table(doc, [("Proposed by", ""), ("Checked by (Treasury / Market Risk)", ""), ("Approved by", "")],
          ("Role", "Name, signature and date"))
    doc.add_heading("Annexure 1 — Financial information", 1)
    doc.add_paragraph("Amounts in INR crore where the source is INR million. Interim periods are not annualised.")
    periods = periods_for(data)
    if periods:
        rows = []
        for label, key in (("Closing net worth", "closing_net_worth"), ("Revenue from operations", "revenue_from_operations"),
                           ("Total income", "total_income"), ("PAT", "profit_after_tax"), ("EBITDA", "ebitda"),
                           ("Operating cash flow", "cash_flow_from_operations"), ("Diluted EPS", "rhp_diluted_eps"),
                           ("Total debt", "total_debt"), ("Cash and equivalents", "cash_and_cash_equivalents"),
                           ("Bad debts written off", "bad_debts_written_off"),
                           ("Warranty write-back", "warranty_write_back"),
                           ("Export revenue share", "export_share")):
            rows.append((label, *(numeric(data.get(key, p), crore=key != "rhp_diluted_eps") for p in periods)))
        for label, numerator, denominator in (("EBITDA margin (%)", "ebitda", "revenue_from_operations"),
                ("PAT / revenue (%)", "profit_after_tax", "revenue_from_operations"),
                ("Return on average net worth (%)", "profit_after_tax", "average_net_worth")):
            rows.append((label, *(numeric(combine_ratio(data.get(numerator, p), data.get(denominator, p))) for p in periods)))
        table(doc, rows, ("Particulars", *periods), widths=(2.4, *((4.6 / len(periods),) * len(periods))))
        refs = sorted({ref for (key, p), fact in data.facts.items() if p in periods for ref in fact.refs})
        doc.add_paragraph("Financial sources: " + "; ".join(refs))
        doc.add_paragraph("Ratios are calculated from the displayed source periods using unrounded inputs. "
                          "A dash indicates missing or non-comparable inputs.")
        doc.add_heading("Financial source map", 2)
        source_rows = []
        for label, key in (("Revenue", "revenue_from_operations"), ("Total income", "total_income"),
                ("PAT", "profit_after_tax"), ("EBITDA", "ebitda"), ("Net worth", "closing_net_worth"),
                ("Average net worth", "average_net_worth"), ("Operating cash flow", "cash_flow_from_operations"),
                ("Diluted EPS", "rhp_diluted_eps"), ("Debt", "total_debt"), ("Cash", "cash_and_cash_equivalents")):
            cells = [p + ": " + "; ".join(f.refs) for p in periods if (f := data.get(key, p)) and f.refs]
            if cells:
                source_rows.append((label, " | ".join(cells)))
        if source_rows:
            table(doc, source_rows, ("Metric", "Period and source"), widths=(2.0, 5.0))
    else:
        doc.add_paragraph("Financial data pending source review.")
    doc.add_heading("Valuation and peer comparison", 1)
    table(doc, [("Price band", band()), ("Diluted EPS", val("rhp_diluted_eps") if not periods else
        annotated(data.get("rhp_diluted_eps", next((p for p in reversed(periods) if p.startswith("FY")), periods[-1])))),
        ("Book value per share", val("book_value_per_share"))], widths=(2.0, 5.0))
    shares = data.get("post_issue_equity_shares")
    latest_fy = next((p for p in reversed(periods) if p.startswith("FY")), "N/A")
    eps = data.get("rhp_diluted_eps", latest_fy)
    scenarios = []
    for label, key in (("Floor", "price_band_floor"), ("Cap", "price_band_cap")):
        price = data.get(key)
        if not price or not isinstance(price.value, Decimal) or price.unit.lower() not in ("inr", "inr/share", "rupees_per_share"):
            continue
        cap = "—"
        if shares and isinstance(shares.value, Decimal) and shares.unit.lower() in ("shares", "count", "equity shares"):
            cap = f"{price.value * shares.value / Decimal(10000000):,.2f}"
        pe = "—"
        if eps and isinstance(eps.value, Decimal) and eps.value > 0 and eps.unit.lower() in ("inr", "inr/share", "rupees_per_share"):
            pe = f"{price.value / eps.value:,.2f}x"
        scenarios.append((label, annotated(price), cap, pe))
    if scenarios:
        table(doc, scenarios, ("Scenario", "Price", "Market cap (INR crore)", "P/E"), widths=(1.0, 2.2, 2.1, 1.7))
        refs = sorted({ref for fact in (shares, eps, data.get("price_band_floor"), data.get("price_band_cap")) if fact for ref in fact.refs})
        doc.add_paragraph("Indicative market cap = price × post-issue shares / 10,000,000. P/E = price / " +
            latest_fy + " diluted EPS. Source inputs: " + "; ".join(refs) + ". Review required.")
    peer_fact = data.get("peers")
    peer_rows = []
    if peer_fact:
        try:
            peer_rows = json.loads(str(peer_fact.value)).get("peers", [])
        except (ValueError, AttributeError, TypeError):
            peer_rows = []
    if peer_rows:
        doc.add_heading("Listed industry peers", 2)
        table(doc, [(r.get("name", "—"), r.get("basis", "—"), r.get("financial_period", "—"),
                     r.get("closing_price") or "—", r.get("pe") or "—", r.get("diluted_eps") or "—",
                     r.get("ronw_percent") or "—", r.get("nav") or "—") for r in peer_rows],
              ("Company", "Basis", "Period", "Price", "P/E", "EPS", "RoNW %", "NAV"),
              widths=(1.75, 1.0, .7, .85, .65, .65, .7, .7))
        dates = sorted({r.get("price_date", "") for r in peer_rows if r.get("price_date")})
        refs = [ref for ref in peer_fact.refs]
        pages = sorted({str(r["page"]) for r in peer_rows if r.get("page")})
        doc.add_paragraph("Closing price date: " + (", ".join(dates) or "not recorded") +
            ". Amounts per share in INR. Source: " + "; ".join(refs) +
            ("; table pages " + ", ".join(pages) if pages else "") +
            (". Extracted values awaiting verification." if not peer_fact.reviewed else "."))
    else:
        doc.add_paragraph("Listed peer comparison pending source review.")
    coverage = memo_coverage(note)
    missing = [simple_key(k) for k, present in coverage.items() if not present]
    doc.add_heading("Draft completeness", 1)
    doc.add_paragraph(f"{sum(coverage.values())} of {len(coverage)} applicable sections populated. "
                      "Populated sections may still contain unverified draft facts.")
    if missing:
        doc.add_paragraph("Sections requiring further evidence or review: " + ", ".join(missing) + ".")
    doc.add_heading("Source register", 1)
    table(doc, [(label, filename) for label, filename in data.sources.values()], ("Reference", "Document"))
    doc.save(path)
