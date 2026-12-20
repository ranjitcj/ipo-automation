from decimal import Decimal
import os
import pytest
from tests.fixtures.tonbo.rubric import extraction_accuracy, metric_mismatches, untraced_facts
from tests.fixtures.tonbo.verified_loader import VerifiedFieldTruth, load_verified_ground_truth
from app.modules.generation.note.sections import Fact

def test_accuracy_reports_altered_value_and_critical_separately():
    truth=[VerifiedFieldTruth("revenue",Decimal(10),"INR crore","FY26","RHP",2),
           VerifiedFieldTruth("pat",Decimal(3),"INR crore","FY26","RHP",3)]
    actual=[{"field_key":"revenue","period":"FY26","value":10,"unit":"INR crore","file":"RHP","page":2},
            {"field_key":"pat","period":"FY26","value":4,"unit":"INR crore","file":"RHP","page":3}]
    report=extraction_accuracy(truth,actual,{"pat"})
    assert report.percent==50 and report.critical_percent==0
    assert report.misses[0][0]=="pat"

def test_traceability_and_numeric_gate_detect_misses():
    assert untraced_facts([Fact("Revenue",10,"INR crore","FY26","RHP p.2"),
                           Fact("PAT",3,"INR crore","FY26","")])[0].label=="PAT"
    assert metric_mismatches({"x":Decimal(1)},{"x":Decimal(2)})

def test_primary_tonbo_gate_requires_verified_evidence():
    truth=load_verified_ground_truth()
    if not truth:
        if os.environ.get("UC2_REQUIRE_TONBO")=="1":
            pytest.fail("Verified Tonbo primary-source ground truth is missing")
        pytest.skip("Primary-source Tonbo ground truth is not yet populated")
    from tests.fixtures.tonbo.coverage import mandatory_coverage
    coverage = mandatory_coverage(truth)
    print(f"Critical extracted catalogue key coverage: {coverage}")
    from tests.fixtures.tonbo.applicability import applicability_report
    applicability = applicability_report(truth)
    print(f"Applicability slots: {applicability['counts']}; unresolved: {applicability['unresolved_slots']}")
    if os.environ.get("UC2_REQUIRE_TONBO") == "1" and coverage["missing_keys"]:
        pytest.fail("Full critical extracted catalogue ground truth is incomplete: " + str(coverage["missing_keys"]))
    from pathlib import Path
    import json
    measured = os.environ.get("UC2_TONBO_EXTRACTION_JSON")
    if measured:
        actual=json.loads(Path(measured).read_text(encoding="utf-8"))
        rows=actual["fields"]
    else:
        from tests.fixtures.tonbo.runner import default_source_dir, SOURCE_FILES
        source_dir = default_source_dir()
        default = source_dir / "02_Public_Input_Data" / "Tonbo imaging India limited RHP.pdf"
        if not default.is_file():
            default = (Path.home() / "Downloads" / "Hackathon Final (1)02e060b" / "Hackathon Final" /
                       "usecase 2_IPO Working Note" / "02_Public_Input_Data" / "Tonbo imaging India limited RHP.pdf")
        path=Path(os.environ.get("UC2_TONBO_RHP", str(default)))
        if not path.is_file():
            if os.environ.get("UC2_REQUIRE_TONBO") == "1":
                pytest.fail("Local Tonbo RHP is missing; set UC2_TONBO_RHP")
            pytest.skip("Local Tonbo RHP is missing; set UC2_TONBO_RHP")
        from tests.fixtures.tonbo.runner import extract_rhp
        source_paths = [source_dir / relative for relative, _, _ in SOURCE_FILES.values()]
        if not all(p.is_file() for p in source_paths):
            if os.environ.get("UC2_REQUIRE_TONBO") == "1":
                pytest.fail("Additional Tonbo sources missing; set UC2_TONBO_SOURCE_DIR")
            pytest.skip("Additional Tonbo source documents are missing")
        from tests.fixtures.tonbo.runner import extract_additional_sources
        rows=extract_rhp(path) + extract_additional_sources(source_dir)
    critical=set(coverage["required_keys"])
    report=extraction_accuracy(truth, rows, critical)
    scoped = {r["field_key"]: r for r in rows}
    for key, value, unit, file in (
        ("anchor_allocation_price", "700", "INR", "Anchor Intimation Letter.pdf"),
        ("bank_facility_rating", "CRISIL BBB+", "rating", "Rating Rationale.pdf"),
        ("bank_facility_rating_outlook", "Stable", "text", "Rating Rationale.pdf"),
    ):
        row = scoped.get(key)
        assert row and row["unit"] == unit and row["file"] == file and row["page"] == 1, key
        assert (Decimal(row["value"]) == Decimal(value) if unit == "INR" else row["value"] == value), key
    from tests.fixtures.tonbo.rubric import structured_accuracy, mandatory_measurement
    expected = json.loads((Path(__file__).resolve().parents[1] / "fixtures/tonbo/structured_verified.json").read_text(encoding="utf-8"))
    structured = structured_accuracy(expected, rows)
    print(f"Structured table checks: {structured}")
    assert not structured["misses"], structured
    measurement = mandatory_measurement(truth, report, structured)
    print(f"Catalogue measurement: {measurement}")
    print(f"Scalar sample: {report.percent}% Critical sample: {report.critical_percent}% Misses: {report.misses}")
    assert report.percent is not None and report.percent >= 95, report.misses


def test_traceability_gate_generated_outputs(tmp_path):
    from dataclasses import replace
    from datetime import date
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from openpyxl import load_workbook
    from app.db.base import Base
    from app.db.models.case import CaseModel
    from app.db.models.document import DocumentModel
    from app.db.models.field import ExtractedFieldModel
    from app.modules.generation.excel.data import workbook_data
    from app.modules.generation.excel.workbook import build_workbook
    from app.modules.generation.note.template import load_template
    from app.modules.generation.note.sections import select_sections, build_section_payload
    from tests.fixtures.tonbo.traceability_gate import untraced_material_facts, untraced_workbook_rows

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(CaseModel(id="trace", issuer_name="Synthetic trace example", issue_type="IPO", structure="OFS"))
        db.flush()
        db.add(DocumentModel(id="source", case_id="trace", document_uid="source",
            file_name="synthetic.pdf", doc_type="RHP", document_kind="pdf_text",
            version_date=date(2026, 1, 1), source_owner="synthetic", confidentiality="PUBLIC",
            sha256="0"*64, size=1, storage_path="synthetic"))
        db.flush()
        for key, value, unit, excerpt in (
            ("issuer_name", "Synthetic trace example", "text", "Synthetic trace example"),
            ("issue_type", "OFS", "text", "Offer for sale"),
            ("revenue_from_operations", Decimal("100"), "INR crore", "Revenue 100 crore"),
        ):
            db.add(ExtractedFieldModel(case_id="trace", field_key=key, unit=unit,
                value_numeric=value if isinstance(value, Decimal) else None,
                value_text=value if isinstance(value, str) else None, period_label="FY26",
                document_id="source", page_no=2, excerpt=excerpt, route="VALIDATION",
                validation_status="verified", run_id="trace"))
        db.flush()
        fields, *_ = workbook_data(db, "trace")
        assert fields and not untraced_workbook_rows(fields)
        output = build_workbook("trace", 1, "default", session=db, output_root=tmp_path)
        wb = load_workbook(output.file_path)
        assert "Source excerpt" in [c.value for c in wb["Extracted_Data"][1]]
        wb.close()
        payloads = [build_section_payload(p, "trace", session=db)
                    for p in select_sections(load_template(), {"regime": "MAINBOARD"})]
        facts = [f for p in payloads for f in p.facts]
        assert any(f.tag == "FACT" for f in facts)
        assert not untraced_material_facts(facts)
        fact = next(f for f in facts if f.tag == "FACT")
        assert untraced_material_facts([replace(fact, source="")])
        assert untraced_material_facts([replace(fact, excerpt="")])
        assert untraced_workbook_rows([{**fields[0], "page": None}])
    engine.dispose()


def test_numerical_accuracy_gate_all_catalogued_formulas():
    from tests.fixtures.tonbo.numeric_gate import test_numerical_accuracy_gate_all_catalogued_formulas as check
    check()


def test_numerical_accuracy_gate_verified_rhp_values():
    from tests.fixtures.tonbo.numeric_gate import test_numerical_accuracy_gate_verified_rhp_values as check
    check()


def test_numerical_unit_normalisation_gate():
    from dataclasses import replace
    from app.modules.calculation.catalogue import load_formula_catalogue
    from app.modules.calculation.engine import calculate_metric
    from tests.fixtures.tonbo.numeric_gate import CATALOGUE, VerifiedFinancialReader
    from tests.fixtures.tonbo.synthetic_unverified import FY26
    class CroreReader(VerifiedFinancialReader):
        def get_effective_value(self, *args, **kwargs):
            row = super().get_effective_value(*args, **kwargs)
            if row and row.unit == "INR million":
                return replace(row, value=row.value / 10, unit="INR crore")
            return row
    catalogue = load_formula_catalogue(CATALOGUE)
    for key in ("revenue_growth", "ebitda_margin", "pat_margin", "ronw_average", "nav_per_share"):
        a = calculate_metric(catalogue, key, "verified", FY26, VerifiedFinancialReader())
        b = calculate_metric(catalogue, key, "verified", FY26, CroreReader())
        assert a.status == b.status == "CALCULATED"
        assert abs(a.result - b.result) <= Decimal(".000001"), key


def test_excel_recalculation_gate(tmp_path):
    import shutil
    from pathlib import Path
    import pytest
    from openpyxl import Workbook
    from app.modules.generation.excel.sheets.ipo_summary import write_ipo_summary
    from app.modules.generation.excel.verify import verify_workbook
    executable = shutil.which("soffice") or shutil.which("libreoffice")
    if not executable:
        candidate = Path("C:/Program Files/LibreOffice/program/soffice.exe")
        executable = str(candidate) if candidate.is_file() else None
    if not executable:
        pytest.skip("LibreOffice is required to verify recalculated Excel values")
    wb = Workbook()
    wb.active.title = "IPO_Summary"
    write_ipo_summary(wb.active, {"price_lower": 665, "price_upper": 700, "post_issue_shares": 57282100})
    path = tmp_path / "summary.xlsx"
    wb.save(path)
    cells = {r[0].value: r[1].coordinate for r in wb.active}
    expected = {("IPO_Summary", cells["Market cap lower (crore)"]): Decimal("3809.25965"),
                ("IPO_Summary", cells["Market cap upper (crore)"]): Decimal("4009.747")}
    result = verify_workbook(path, expected, soffice=executable)
    assert result.status == "PASS", result.mismatches
