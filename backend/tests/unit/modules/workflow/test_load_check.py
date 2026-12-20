import importlib.util
from pathlib import Path

def test_timing_report_records_failure_and_stops():
    path = Path(__file__).resolve().parents[5] / "scripts/load_check.py"
    spec = importlib.util.spec_from_file_location("load_check", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    def fail():
        raise ValueError("example")
    results = module.run_timed([("first", lambda: None), ("second", fail), ("third", lambda: None)])
    assert [r["status"] for r in results] == ["DONE", "FAILED"]
    assert results[1]["error_type"] == "ValueError"
    assert all(r["seconds"] >= 0 for r in results)
