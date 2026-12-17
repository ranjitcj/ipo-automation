"""
R-11 freeze & coverage inspection report for calculation/funding.py.

`calculation/funding.py` is frozen per v4 remediation R-11: no logic is removed
and no new features are added to funding.py. This module documents which
top-level functions feed the `IPO_Working` sheet versus unreferenced extras.
"""

from __future__ import annotations

import ast
from pathlib import Path


FUNDING_PATH = Path(__file__).resolve().with_name("funding.py")

# Functions referenced by the `IPO_Working` sheet (spec 3.10)
IPO_WORKING_KEEP_FUNCTIONS = frozenset(
    {
        "compute_funding_and_return_model",
        "_compute_days_blocked",
        "_compute_cost_line",
        "_is_gmp_stale",
    }
)

# Functions not required by the Data Document and unreferenced by any writer
UNREFERENCED_FUNDING_FUNCTIONS = frozenset(
    {
        "_amount_for_shares",
        "compute_funding_requirement",
        "compute_affordable_lots",
        "compute_funding_balance",
        "compute_funding_plan",
    }
)


def inspect_funding_coverage() -> dict[str, tuple[str, ...]]:
    """Inspect AST top-level functions in funding.py and classify writer coverage."""
    source = FUNDING_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)
    all_defs = [
        node.name
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    ]

    kept = tuple(name for name in all_defs if name in IPO_WORKING_KEEP_FUNCTIONS)
    unreferenced = tuple(
        name for name in all_defs if name in UNREFERENCED_FUNDING_FUNCTIONS
    )
    missing_from_file = tuple(
        sorted((IPO_WORKING_KEEP_FUNCTIONS | UNREFERENCED_FUNDING_FUNCTIONS) - set(all_defs))
    )

    return {
        "all_functions": tuple(all_defs),
        "kept_for_ipo_working": kept,
        "unreferenced_by_any_writer": unreferenced,
        "missing_from_file": missing_from_file,
    }
