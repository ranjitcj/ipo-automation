from pathlib import Path
from hashlib import sha256
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from openpyxl import load_workbook
from app.db.base import Base
from app.db.models import CaseModel
from app.modules.generation.excel.workbook import build_workbook
from app.modules.generation.excel.verify import verify_workbook

def test_workbook_sheets_and_hash(tmp_path):
    engine=create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(CaseModel(id="case",issuer_name="Test",issue_type="IPO",structure="OFS"))
        db.flush()
        out=build_workbook("case",1,"default",session=db,output_root=tmp_path,
                           model_inputs={"price_lower":665,"price_upper":700,"proposed_amount":595,
                           "subscription_multiples":[25,50],"scenarios":[(250,40)]})
        assert not out.partial
        assert sha256(Path(out.file_path).read_bytes()).hexdigest()==out.sha256
        wb=load_workbook(out.file_path)
        assert len(wb.sheetnames)==14
        assert wb.defined_names["s_price_upper"].attr_text=="'IPO_Summary'!$B$3"
        assert any(c.data_type=="f" for row in wb["IPO_Working"] for c in row)
        wb.close()
    engine.dispose()

def test_verifier_missing_executable(monkeypatch,tmp_path):
    monkeypatch.setattr("app.modules.generation.excel.verify.shutil.which",lambda _: None)
    assert verify_workbook(tmp_path/"unused.xlsx").status=="SKIPPED"

def test_tonbo_synthetic_market_cap_formula(tmp_path):
    from decimal import Decimal
    from tests.fixtures.tonbo.synthetic_unverified import TONBO_RAW_FIELDS
    from app.modules.generation.excel.sheets.ipo_summary import write_ipo_summary
    from openpyxl import Workbook
    price = TONBO_RAW_FIELDS[("issue_price", 0)][0]
    shares = TONBO_RAW_FIELDS[("post_issue_equity_shares", 0)][0]
    wb = Workbook()
    ws = wb.active
    ws.title = "IPO_Summary"
    write_ipo_summary(ws, {"price_upper":price,"post_issue_shares":shares})
    assert wb.defined_names["s_price_upper"].attr_text == "'IPO_Summary'!$B$3"
    row = next(r for r in ws if r[0].value == "Market cap upper (crore)")
    assert row[1].data_type == "f"
    assert (price * shares / Decimal(10000000)).quantize(Decimal(".01")) == Decimal("4009.75")
