import json
from pathlib import Path
from tests.fixtures.tonbo.verified_loader import load_verified_ground_truth

ROOT = Path(__file__).resolve().parents[3]

def test_third_party_register_covers_direct_dependencies():
    register = (ROOT / "docs/THIRD_PARTY_REGISTER.md").read_text(encoding="utf-8")
    requirements = (ROOT / "backend/requirements.txt").read_text(encoding="utf-8")
    for line in requirements.splitlines():
        if line.strip() and not line.startswith("#"):
            assert line.strip() in register
    package = json.loads((ROOT / "frontend/package.json").read_text(encoding="utf-8"))
    for name, version in package["dependencies"].items():
        assert name + " " + version in register

def test_evaluation_report_matches_cited_sample():
    report = json.loads((ROOT / "docs/tonbo_coverage.json").read_text(encoding="utf-8"))
    truth = load_verified_ground_truth()
    assert report["sample_values"] == len(truth)
    assert report["sample_keys"] == len({t.field_key for t in truth})
    from tests.fixtures.tonbo.coverage import mandatory_coverage
    expected = mandatory_coverage(truth)
    assert all(report[key] == value for key, value in expected.items())


def test_open_exceptions_match_applicability_register():
    from tests.fixtures.tonbo.applicability import REGISTER
    register = json.loads(REGISTER.read_text(encoding="utf-8"))
    report = json.loads((ROOT / "docs/tonbo_open_exceptions.json").read_text(encoding="utf-8"))
    rows = report["exceptions"]
    assert len(rows) == 8 and len({r["field_key"] for r in rows}) == 8
    assert sum(r["status"] == "PENDING" for r in rows) == 6
    assert sum(r["status"] == "MANUAL_REVIEW" for r in rows) == 2
    for row in rows:
        assert register[row["field_key"]]["status"] == row["status"]
        assert row["severity"] in {"CRITICAL", "NON_CRITICAL"}
        assert row["reason"] and row["action"]
