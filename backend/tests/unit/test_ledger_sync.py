"""Ledger integrity tests for R-14 and 15.8."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[2]
LEDGER_PATH = BACKEND_DIR / "tests" / "TEST_LEDGER.md"


def _parse_per_test_rows(markdown: str) -> list[dict[str, str]]:
    lines = markdown.splitlines()
    in_section = False
    rows: list[dict[str, str]] = []
    for line in lines:
        if line.startswith("## Per-Test Execution Ledger"):
            in_section = True
            continue
        if in_section:
            if line.startswith("## "):
                break
            if not line.startswith("| `tests/"):
                continue
            parts = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if len(parts) != 8:
                continue
            rows.append(
                {
                    "test_id": parts[0].strip("`"),
                    "scope": parts[1],
                    "designed": parts[2],
                    "implemented": parts[3],
                    "executed": parts[4],
                    "passed": parts[5],
                    "failed": parts[6],
                    "fixture_status": parts[7],
                }
            )
    return rows


def test_r14_and_15_8_ledger_row_count_equals_pytest_collected_count():
    ledger_rows = _parse_per_test_rows(LEDGER_PATH.read_text(encoding="utf-8"))
    assert ledger_rows, "Per-Test Execution Ledger table is missing rows"

    if os.environ.get("UC2_SKIP_LEDGER_SUBPROCESS") != "1":
        env = dict(os.environ)
        env["UC2_SKIP_LEDGER_SUBPROCESS"] = "1"
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", "--collect-only", "-q"],
            cwd=str(BACKEND_DIR),
            capture_output=True,
            text=True,
            env=env,
            timeout=60,
        )
        assert proc.returncode == 0, proc.stderr
        collected = [
            line.strip()
            for line in proc.stdout.splitlines()
            if line.strip().startswith("tests/") and "::" in line.strip()
        ]
        assert len(ledger_rows) == len(collected)
        assert {row["test_id"] for row in ledger_rows} == set(collected)


def test_r10_ledger_marks_unverified_tonbo_fixture_tests_honestly():
    ledger_rows = _parse_per_test_rows(LEDGER_PATH.read_text(encoding="utf-8"))
    tonbo_golden = [
        row
        for row in ledger_rows
        if "test_tonbo_golden.py" in row["test_id"] and row["passed"] == "Yes"
    ]
    assert tonbo_golden
    for row in tonbo_golden:
        assert row["fixture_status"] == "passed on unverified fixture"
