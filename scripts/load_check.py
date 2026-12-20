"""Time a local IPO pipeline using an isolated in-memory database."""
import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

def run_timed(stages):
    results = []
    for name, run in stages:
        start = perf_counter()
        try:
            counts = run()
            results.append({"stage": name, "seconds": round(perf_counter() - start, 3),
                            "status": getattr(counts, "status", "DONE"),
                            "counts": getattr(counts, "counts", {})})
        except Exception as exc:
            results.append({"stage": name, "seconds": round(perf_counter() - start, 3),
                            "status": "FAILED", "error_type": type(exc).__name__})
            break
    return results

def main():
    from sqlalchemy import create_engine, func, select
    from sqlalchemy.orm import Session
    from app.db.base import Base
    from app.db.models.case import CaseModel
    from app.db.models.document import DocumentModel
    from app.db.models.page import DocumentPageModel
    from app.modules.workflow.stages import (ingest_stage, parse_stage, extract_stage,
        validate_stage, calculate_stage, policy_stage, regulatory_stage, StageResult)
    from app.modules.workflow.outputs import build_outputs
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    try:
        with TemporaryDirectory() as output_dir, Session(engine) as db:
            db.add(CaseModel(id="timing", issuer_name=manifest["issuer_name"], issue_type="IPO",
                             structure=manifest.get("structure", "OFS"), regime=manifest.get("regime", "MAINBOARD")))
            db.flush()
            for i, item in enumerate(manifest["documents"]):
                path = Path(item["path"]).expanduser().resolve()
                if not path.is_file():
                    raise FileNotFoundError(path)
                db.add(DocumentModel(case_id="timing", document_uid=str(i), file_name=path.name,
                    doc_type=item["type"], document_kind=item["kind"], version_date=date.fromisoformat(item["version_date"]),
                    source_owner=item.get("source_owner", "issuer"), confidentiality=item.get("confidentiality", "PUBLIC"),
                    reference_only=item.get("reference_only", False), sha256=sha256(path.read_bytes()).hexdigest(),
                    size=path.stat().st_size, storage_path=str(path)))
            db.flush()
            def invoke(fn):
                def run():
                    with db.begin_nested():
                        return fn("timing", session=db)
                return run
            def generate(case_id, *, session):
                ids, messages = build_outputs(case_id, 1, session=session, output_root=output_dir)
                return StageResult("DONE_WITH_EXCEPTIONS" if messages else "DONE", {"outputs": len(ids)}, messages)
            stages = [(name, invoke(fn)) for name, fn in (
                ("INGEST", ingest_stage), ("PARSE", parse_stage), ("EXTRACT", extract_stage),
                ("VALIDATE", validate_stage), ("CALCULATE", calculate_stage), ("POLICY", policy_stage),
                ("REG_CHECK", regulatory_stage), ("GENERATE", generate))]
            results = run_timed(stages)
            pages = db.scalar(select(func.count()).select_from(DocumentPageModel))
            report = {"indexed_pages": pages, "stages": results,
                      "total_seconds": round(sum(r["seconds"] for r in results), 3),
                      "manual_baseline": "Not measured"}
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")
            return 1 if any(r["status"] in {"FAILED", "BLOCKED"} for r in results) else 0
    finally:
        engine.dispose()

if __name__ == "__main__":
    raise SystemExit(main())
