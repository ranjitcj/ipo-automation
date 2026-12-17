# UC2 Test Ledger

Progress vocabulary: `Designed` / `Implemented` / `Executed` / `Passed` / `Failed`

## Unit Summary

| Unit | Scope | Test Files | Status |
|---|---|---|---|
| Unit 1 | Foundation hardening (`config`, `database`, `main`, `clock`, `exceptions`, `hashing`, `logging`, `alembic`) | `tests/unit/test_*.py`, `tests/unit/core/test_clock.py`, `test_exceptions.py`, `test_hashing.py`, `test_logging.py`, `tests/integration/test_alembic.py` | Executed / Passed |
| Unit 2 | Numeric, unit, and period utilities (`numeric`, `units`, `periods`) | `tests/unit/core/test_numeric.py`, `test_units.py`, `test_periods.py` | Executed / Passed |
| Unit 3 | Calculation engine and formula catalogue (`3.1`–`3.13`, Tonbo golden, independent recompute) | `tests/unit/modules/calculation/test_*.py` | Executed / Passed |
| Units 4–17 | Policy engine, DB models/repos, ingestion, parsing, extraction, validation, exceptions, review, generation, API, E2E, frontend, finalisation | — | Designed |

## Unit 3 Function-to-Test Coverage

| Function | Spec IDs | Test File | Status |
|---|---|---|---|
| `3.1 load_formula_catalogue` | `3.1-T1` to `3.1-T5` + prod 27-formula check | `tests/unit/modules/calculation/test_catalogue.py` | Passed |
| `3.2 resolve_inputs` | `3.2-T1` to `3.2-T4` | `tests/unit/modules/calculation/test_resolver.py` | Passed |
| `3.3 evaluate_formula` | `3.3-T1` to `3.3-T5` (`UnsafeExpression`, `DIV_ZERO`, `NEG_DENOM`) | `tests/unit/modules/calculation/test_evaluator.py`, `test_engine.py` | Passed |
| `3.4 check_comparability` | `3.4-T1` to `3.4-T3` + point-in-time same-date | `tests/unit/modules/calculation/test_engine.py` | Passed |
| `3.5 calculate_metric` / `compute_metric` | `3.5-T1` to `3.5-T5` (`CALCULATED_LOW_CONFIDENCE`, `InMemoryMetricRepository`) | `tests/unit/modules/calculation/test_engine.py` | Passed |
| `3.6 compute_all` | `3.6-T1` to `3.6-T4` | `tests/unit/modules/calculation/test_engine.py`, `test_catalogue.py` | Passed |
| `3.7 compute_allotment_and_holding` | `3.7-T1` to `3.7-T6` | `tests/unit/modules/calculation/test_allotment.py` | Passed |
| `3.8 compute_max_shares_at_lot` | `3.8-T1` to `3.8-T4` | `tests/unit/modules/calculation/test_allotment.py` | Passed |
| `3.9 compute_stop_loss` | `3.9-T1` to `3.9-T3` | `tests/unit/modules/calculation/test_allotment.py` | Passed |
| `3.10 compute_funding_and_return_model` | `3.10-T1` to `3.10-T5` | `tests/unit/modules/calculation/test_funding.py` | Passed |
| `3.11 recompute_dependents` | `3.11-T1` to `3.11-T3` + transitive propagation | `tests/unit/modules/calculation/test_engine.py` | Passed |
| `3.12 reconcile_with_reported` | `3.12-T1` to `3.12-T4` | `tests/unit/modules/calculation/test_reconcile.py` | Passed |
| `3.13 valuation_sensitivity` | `3.13-T1` to `3.13-T4` | `tests/unit/modules/calculation/test_sensitivity.py` | Passed |
| Section F Golden & Independent Recompute | All 27 formulas + `scripts/recompute_tonbo.py` | `tests/unit/modules/calculation/test_tonbo_golden.py` | Passed |
