# UC2 Test Ledger

Progress vocabulary: `Designed` / `Implemented` / `Executed` / `Passed` / `Failed`

## Unit Summary

| Unit | Scope | Test Files | Status |
|---|---|---|---|
| Unit 1 | Foundation hardening (`config`, `database`, `main`, `core/enums`, `clock`, `exceptions`, `hashing`, `logging`, `alembic`, Docker/LibreOffice `R-1`–`R-3`, `R-17`, `R-18`) | `tests/unit/test_*.py`, `tests/unit/core/test_*.py`, `tests/integration/test_*.py` | Executed / Passed (R-18 live container checks Skipped when Docker daemon stopped) |
| Unit 2 | Numeric, unit, and period utilities (`numeric`, `units`, `periods`) | `tests/unit/core/test_numeric.py`, `test_units.py`, `test_periods.py` | Executed / Passed |
| Unit 3 | Calculation engine, formula/field catalogues, v4 remediations (`3.1`–`3.13`, `R-7`, `R-9`, `R-10`, `R-11`, `R-12`, `R-15`, `R-16`, Tonbo golden & recompute) | `tests/unit/modules/calculation/test_*.py` | Executed / Passed |
| Unit 4 | Policy rule engine, context builder, dynamic profitability, limits (`4.1`–`4.14`, `R-4`, `R-5`, `R-6`, `R-8`, `R-13`) | `tests/unit/modules/policy/test_*.py`, `tests/unit/modules/policy/checks/test_*.py` | Executed / Passed |
| Unit 5 | DB models, Alembic migrations (`0002`–`0004`), immutability triggers, PostgreSQL 16 repositories (`5.1`–`5.7`) | `tests/unit/db/**/*.py`, `tests/integration/test_alembic.py` | Executed / Passed |
| Unit 6 | Ingestion (`6.1`–`6.7`: validate, storage, register, snapshots, staleness, document kind, sheet quarantine) | `tests/unit/modules/ingestion/test_*.py` | Executed / Passed |
| Unit 7 | Parsing & Document Readers (`7.1`–`7.12`: PDF text, scanned detection, page render, OCR hook, table extraction, page index, RHP sections, anchor allocation, NSE issue info & post-anchor, price band ad, rating rationale, Office PPTX/DOCX/XLSX reader) | `tests/unit/modules/parsing/test_*.py` | Executed / Passed |
| Units 8–17 | Extraction, validation, exceptions, review, generation, API, E2E, frontend, finalisation | — | Designed (`R-14` / `15.8` ledger sync Executed / Passed) |

## Units 1–4 v4 Remediations Coverage

| Remediation | Scope | Test File | Status |
|---|---|---|---|
| `R-1` | `/api/v1/health` readiness endpoint + `App.jsx` match | `tests/unit/test_main.py` | Executed / Passed |
| `R-2` | Pinned `requirements.txt` & document/PDF/office library imports | `tests/unit/test_main.py` | Executed / Passed |
| `R-3` | `.docx`/`.pptx`/`.html`/`.htm` extensions & `config_data` defaults | `tests/unit/test_config.py` | Executed / Passed |
| `R-4` | `au_bank_v1.yaml` `transcribed` reset, distinct `verified_by`, `DEMO-UNVERIFIED` mode | `tests/unit/modules/policy/test_loader.py`, `test_rule_engine.py` | Executed / Passed (awaiting human 2nd verifier sign-off) |
| `R-5` | Dynamic latest-N completed fiscal year profitability & interim exclusion flag | `tests/unit/modules/policy/checks/test_profitability.py` | Executed / Passed |
| `R-6` | Annual IPO Limit (`annual_ipo_envelope`, `annual_utilised`, before/after/headroom) | `tests/unit/modules/policy/test_limits.py` | Executed / Passed |
| `R-7` | Populated 56-field `field_catalogue.yaml` + cross-catalogue reference validation | `tests/unit/modules/calculation/test_field_catalogue.py` | Executed / Passed |
| `R-8` | `build_evaluation_context(case_id)` replacing ad-hoc dict assembly | `tests/unit/modules/policy/test_context.py` | Executed / Passed |
| `R-9` | Dynamic list-based `peer_median_pe` (odd/even/0 included/excluded retained) | `tests/unit/modules/calculation/test_v4_remediations.py` | Executed / Passed |
| `R-10` | Renamed `synthetic_unverified.py`, `ground_truth_verified.json` citation guard | `tests/unit/modules/calculation/test_v4_remediations.py` | Executed / Passed |
| `R-11` | Frozen `funding.py` writer-coverage report (`funding_coverage.py`) | `tests/unit/modules/calculation/test_v4_remediations.py` | Executed / Passed |
| `R-12` | Period-derived CAGR span & floor/cap `post_offer_market_cap` band call | `tests/unit/modules/calculation/test_v4_remediations.py` | Executed / Passed |
| `R-13` | Free float missing lock-in -> overall `MANUAL_REVIEW`, policy line `BLOCKED` | `tests/unit/modules/policy/checks/test_free_float.py` | Executed / Passed |
| `R-14` / `15.8` | Per-test ledger row count equals pytest collected count | `tests/unit/test_ledger_sync.py` | Executed / Passed |
| `R-15` | `expected_unit` & `normalize_unit()` in `resolve_inputs()` with original lineage | `tests/unit/modules/calculation/test_v4_remediations.py` | Executed / Passed |
| `R-16` | `nav_per_share` & `ronw_*` RHP definition alignment & reconciliation MISMATCH | `tests/unit/modules/calculation/test_v4_remediations.py` | Executed / Passed |
| `R-17` | `REG_UNCERTAINTY`, `REGULATORY_BREACH`, `REG_SOURCE_STALE`, `NOT_APPLICABLE`, `UNVERIFIED` enums | `tests/unit/core/test_enums.py` | Executed / Passed |
| `R-18` | Dockerfile & Compose LibreOffice config; container runtime checks | `tests/integration/test_docker_libreoffice.py` | Static Passed; 3 container checks Skipped (Docker Desktop not running) |

## Per-Test Execution Ledger (704 collected tests)

| Test ID | Unit / Scope | Designed | Implemented | Executed | Passed | Failed | Fixture Status |
|---|---|---|---|---|---|---|---|
| `tests/integration/test_alembic.py::test_1_9_T1_upgrade_head_succeeds` | Unit 5 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/integration/test_alembic.py::test_1_9_T2_downgrade_and_upgrade_repeatable` | Unit 5 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/integration/test_docker_libreoffice.py::test_r18_dockerfile_and_compose_include_libreoffice_and_backend` | Unit 1 / R-18 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/integration/test_docker_libreoffice.py::test_r18_soffice_version_succeeds_in_container` | Unit 1 / R-18 | Yes | Yes | No | No | No | skipped (host Docker unavailable) |
| `tests/integration/test_docker_libreoffice.py::test_r18_sample_docx_converts_to_pdf_with_pages` | Unit 1 / R-18 | Yes | Yes | No | No | No | skipped (host Docker unavailable) |
| `tests/integration/test_docker_libreoffice.py::test_r18_sample_xlsx_recalculates_formula_cell` | Unit 1 / R-18 | Yes | Yes | No | No | No | skipped (host Docker unavailable) |
| `tests/unit/core/test_clock.py::test_1_6_T1_result_is_timezone_aware_utc` | Unit 1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_clock.py::test_1_6_T2_clock_can_be_monkeypatched` | Unit 1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_enums.py::test_r17_exception_type_includes_regulatory_members` | Unit 1 / R-17 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_enums.py::test_r17_compliance_status_includes_not_applicable_and_unverified` | Unit 1 / R-17 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_exceptions.py::test_1_5_T1_not_found_returns_404` | Unit 1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_exceptions.py::test_1_5_T2_unexpected_exception_returns_500` | Unit 1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_exceptions.py::test_1_5_T3_details_serialised` | Unit 1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_hashing.py::test_1_7_T1_known_string_hash` | Unit 1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_hashing.py::test_1_7_T2_large_file_hash` | Unit 1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_hashing.py::test_1_7_T3_missing_file` | Unit 1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_hashing.py::test_1_7_T4_chain_hash_key_order_independent` | Unit 1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_logging.py::test_1_4_T1_json_logging` | Unit 1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_logging.py::test_1_4_T2_case_context` | Unit 1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_logging.py::test_1_4_T3_api_key_masked` | Unit 1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_is_placeholder_true[[bullet]]` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_is_placeholder_true[ [bullet] ]` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_is_placeholder_true[[*]]` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_is_placeholder_true[[\u25cf]]` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_is_placeholder_true[[\u2022]]` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_is_placeholder_true[(*)]` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_is_placeholder_false[0]` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_is_placeholder_false[]` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_is_placeholder_false[ ]` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_is_placeholder_false[100]` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_is_placeholder_false[14.03%]` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_is_placeholder_false[None]` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_is_placeholder_false[123]` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_parse_indian_number_international_format` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_parse_indian_number_accounting_negative` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_parse_indian_number_indian_grouping` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_parse_indian_number_nil` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_parse_indian_number_invalid_letters` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_parse_indian_number_placeholder` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_parse_indian_number_zero_preserves_scale` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_parse_indian_number_unicode_minus` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_parse_indian_number_en_dash` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_parse_indian_number_footnote` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_parse_indian_number_invalid_grouping` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_parse_indian_number_scientific_notation` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_parse_percentage_positive` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_parse_percentage_negative` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_parse_percentage_invalid` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_parse_percentage_requires_percent_symbol` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_to_decimal_integer` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_to_decimal_string` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_to_decimal_existing_decimal` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_to_decimal_rejects_float` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_to_decimal_rejects_boolean` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_to_decimal_rejects_nan` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_within_tolerance_boundary` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_within_tolerance_outside_boundary` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_within_tolerance_negative_tolerance` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_round_for_display_positive_half_up` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_round_for_display_negative_half_up` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_round_for_display_zero_places` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_round_for_display_negative_places` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_to_decimal_rejects_decimal_nan` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_to_decimal_rejects_decimal_infinity` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_parse_indian_number_bracket_footnote` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_parse_indian_number_dagger_footnote` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_parse_indian_number_negative_zero` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_parse_percentage_indian_grouping` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_numeric.py::test_within_tolerance_rejects_nan` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_parse_fy2026` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_parse_fy26` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_parse_fiscal_2026` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_parse_q1_fy27` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_parse_three_months_ended` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_parse_three_months_ended_with_comma` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_parse_3m_jun_26` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_parse_point_in_time` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_parse_period_preserves_original_label` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_parse_q4_fy27` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_parse_leap_year_point_in_time` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_parse_invalid_period` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_parse_empty_period` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_parse_non_string_period` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_parse_invalid_date` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_parse_invalid_quarter` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_parse_invalid_three_month_end_date` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_fy25_and_fy26_comparable` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_fy26_and_q1_fy27_not_comparable` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_two_point_in_time_periods_comparable` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_interim_periods_with_same_duration_comparable` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_different_interim_durations_not_comparable` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_non_period_arguments_rejected` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_annualisation_guard_rejects_interim` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_annualisation_guard_accepts_annual` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_annualisation_guard_accepts_point_in_time` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_annualisation_guard_rejects_non_period` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_all_indian_financial_quarters[Q1 FY27-expected_start0-expected_end0]` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_all_indian_financial_quarters[Q2 FY27-expected_start1-expected_end1]` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_all_indian_financial_quarters[Q3 FY27-expected_start2-expected_end2]` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_periods.py::test_all_indian_financial_quarters[Q4 FY27-expected_start3-expected_end3]` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_units.py::test_inr_million_to_crore` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_units.py::test_lakh_to_crore` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_units.py::test_percent_to_inr_rejected` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_units.py::test_unknown_unit_rejected` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_units.py::test_zero_conversion` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_units.py::test_same_unit_returns_same_value` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_units.py::test_crore_to_inr` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_units.py::test_inr_to_lakh` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_units.py::test_shares_to_count_rejected` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_units.py::test_rupees_per_share_to_inr_rejected` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_units.py::test_float_value_rejected` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_units.py::test_unknown_target_unit_rejected` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/core/test_units.py::test_negative_amount_conversion` | Unit 2 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/db/repositories/test_audit_repo.py::test_5_7_t1_three_appends_increment_seq_and_chain_hashes` | Unit 5 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/db/repositories/test_audit_repo.py::test_5_7_t2_two_threads_append_concurrently_without_duplicate_seq` | Unit 5 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/db/repositories/test_audit_repo.py::test_5_7_t3_direct_update_on_audit_events_rejected` | Unit 5 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/db/repositories/test_document_repo.py::test_5_2_t1_add_then_get_returns_same_data` | Unit 5 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/db/repositories/test_document_repo.py::test_5_2_t2_get_unknown_id_raises_not_found` | Unit 5 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/db/repositories/test_document_repo.py::test_5_2_t3_list_filters_by_doc_type_and_confidentiality` | Unit 5 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/db/repositories/test_field_repo.py::test_5_4_t1_no_override_returns_extracted_value` | Unit 5 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/db/repositories/test_field_repo.py::test_5_4_t2_with_override_returns_override_value_and_id` | Unit 5 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/db/repositories/test_field_repo.py::test_5_4_t3_two_unresolved_conflicting_rows_return_status_conflict` | Unit 5 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/db/repositories/test_field_repo.py::test_5_4_t4_absent_field_returns_not_available` | Unit 5 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/db/repositories/test_metric_compliance_exception_repos.py::test_5_6_t1_save_metrics_and_compliance_for_run1_and_run2` | Unit 5 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/db/repositories/test_metric_compliance_exception_repos.py::test_5_6_t2_and_t3_exception_upsert_dedupes_and_reopens_resolved` | Unit 5 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/db/repositories/test_override_repo.py::test_5_5_t1_two_overrides_history_length_two_original_unchanged` | Unit 5 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/db/repositories/test_override_repo.py::test_5_5_t2_empty_reason_raises_validation_failed` | Unit 5 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/db/repositories/test_page_repo.py::test_5_3_t1_insert_554_pages_count_ordered` | Unit 5 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/db/repositories/test_page_repo.py::test_5_3_t2_page_out_of_range_raises_not_found` | Unit 5 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/db/repositories/test_page_repo.py::test_5_3_t3_search_text_ilike_returns_expected_pages` | Unit 5 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/db/test_schema_and_triggers.py::test_5_1_t1_duplicate_document_checksum_in_same_case_rejected` | Unit 5 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/db/test_schema_and_triggers.py::test_5_1_t2_update_on_extracted_fields_rejected_by_pg_trigger` | Unit 5 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/db/test_schema_and_triggers.py::test_5_1_t3_delete_on_audit_events_rejected_by_pg_trigger` | Unit 5 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/db/test_schema_and_triggers.py::test_5_1_update_and_delete_on_documents_and_pages_rejected_by_pg_trigger` | Unit 5 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/db/test_schema_and_triggers.py::test_5_1_t4_money_columns_are_numeric_round_trip_keeps_exact_scale` | Unit 5 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_allotment.py::test_3_7_t1_allotment_at_25x` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_allotment.py::test_3_7_t2_allotment_at_50x` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_allotment.py::test_3_7_t3_concentration_boundary_at_11_9x` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_allotment.py::test_3_7_t4_holding_boundary_at_14x_and_15x` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_allotment.py::test_3_7_t5_breakeven_multiples` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_allotment.py::test_3_7_t6_missing_multiple_returns_blocked` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_allotment.py::test_3_7_invalid_multiple_returns_blocked` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_allotment.py::test_3_7_missing_lot_size_returns_blocked` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_allotment.py::test_3_7_float_input_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_allotment.py::test_3_7_invalid_price_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_allotment.py::test_3_8_t1_max_shares_at_700` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_allotment.py::test_3_8_t2_max_shares_at_665` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_allotment.py::test_3_8_t3_amount_below_one_lot` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_allotment.py::test_3_8_t4_zero_lot_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_allotment.py::test_3_8_quantity_never_exceeds_amount` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_allotment.py::test_3_9_t1_stop_loss_at_700` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_allotment.py::test_3_9_t2_stop_loss_at_665` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_allotment.py::test_3_9_t3_zero_acquisition_price_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_allotment.py::test_3_9_float_input_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_allotment.py::test_3_9_stop_loss_cannot_equal_100_percent` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_valid_catalogue_and_stable_hash` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_duplicate_formula_id_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_undeclared_input_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_unknown_unit_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_ronw_closing_and_average_are_distinct` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_attribute_access_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_arbitrary_function_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_float_constant_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_missing_catalogue_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_duplicate_input_name_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_same_field_with_different_period_offsets` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_approved_function_cannot_be_used_as_variable` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_unknown_function_name_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_duplicate_dependencies_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_expression_rejects_invalid_syntax` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_expression_rejects_unsupported_syntax[revenue.amount]` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_expression_rejects_unsupported_syntax[revenue[0]]` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_expression_rejects_unsupported_syntax[[x for x in revenue]]` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_expression_rejects_unsupported_syntax[lambda: revenue]` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_expression_rejects_unsupported_syntax[{'revenue': revenue}]` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_expression_rejects_undeclared_name` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_expression_rejects_boolean_constant` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_expression_rejects_float_constant` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_expression_rejects_keyword_arguments` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_expression_rejects_invalid_abs_arguments[abs()]` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_expression_rejects_invalid_abs_arguments[abs(1, 2)]` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_expression_rejects_empty_min_max[min()]` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_expression_rejects_empty_min_max[max()]` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_expression_rejects_unknown_function` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_expression_rejects_attribute_function_call` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_duplicate_formula_dependencies_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_self_dependency_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_three_formula_circular_dependency_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_shared_dependency_is_accepted` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_catalogue_hash_is_deterministic` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_catalogue_hash_changes_when_expression_changes` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_malformed_yaml_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_empty_yaml_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_non_mapping_catalogue_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_unsupported_schema_version_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_missing_formulas_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_formulas_must_be_list` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_missing_formula_properties_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_invalid_formula_id_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_empty_formula_expression_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_invalid_display_places_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_empty_formula_inputs_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_unknown_dependency_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_catalogue_formulas_are_immutable` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_production_formula_catalogue_loads_all_spec_formulas` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_catalogue.py::test_expression_allows_exponentiation_for_cagr` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_successful_calculation` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_calculation_preserves_input_lineage` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_catalogue_version_preserved` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_metric_has_unique_id` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_missing_input_returns_missing_status` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_conflict_returns_blocked_input` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_division_by_zero_returns_blocked_metric` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_display_rounding` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_unknown_formula_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_empty_case_id_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_invalid_catalogue_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_positive_denominator_accepts_positive_value` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_positive_denominator_rejects_zero` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_positive_denominator_rejects_negative` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_negative_numerator_is_allowed` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_comparable_periods_accepted` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_non_comparable_periods_blocked` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_invalid_period_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_invalid_field_reader_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_empty_formula_id_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_positive_denominator_without_division_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_positive_denominator_with_nested_expression` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_policy_expression_arithmetic` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_policy_expression_unary_negative` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_policy_expression_unary_positive` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_policy_expression_abs` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_policy_expression_min` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_policy_expression_max` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_policy_expression_unknown_variable` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_policy_expression_rejects_boolean_constant` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_policy_expression_rejects_float_constant` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_policy_expression_rejects_unsupported_operator` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_policy_expression_rejects_keyword_arguments` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_policy_expression_rejects_unsupported_function` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_policy_denominator_internal_division_by_zero` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_policy_multiple_denominators_positive` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_policy_multiple_denominators_second_negative` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_comparable_period_validation_empty_inputs` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_comparable_period_validation_all_inputs_match` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_comparable_period_validation_second_input_mismatches` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_evaluation_without_value_returns_blocked` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_rounding_invalid_operation_returns_blocked` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_3_11_t1_change_revenue_recomputes_only_revenue_dependents` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_3_11_t2_change_eps_recomputes_pe_ratio_with_before_and_after` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_3_11_t3_unused_field_returns_empty_list` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_3_11_transitive_dependency_propagates_updated_metric` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_3_4_point_in_time_same_date_comparable_with_annual` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_3_5_t1_and_t2_tonbo_ebitda_and_pat_margins` | Unit 3 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_engine.py::test_3_5_t4_negative_eps_in_pe_returns_not_meaningful` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_3_5_low_confidence_input_sets_calculated_low_confidence_status` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_3_5_t5_metric_persisted_with_inputs_and_field_ids` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_3_6_t1_compute_all_dependency_order` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_engine.py::test_3_6_t3_compute_all_full_tonbo_fixture_and_blocked_record` | Unit 3 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_engine.py::test_3_6_t4_compute_all_idempotent_two_versions` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_evaluator.py::test_addition` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_evaluator.py::test_subtraction` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_evaluator.py::test_multiplication` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_evaluator.py::test_division` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_evaluator.py::test_decimal_arithmetic_without_float` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_evaluator.py::test_parentheses` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_evaluator.py::test_unary_negative` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_evaluator.py::test_abs_function` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_evaluator.py::test_min_function` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_evaluator.py::test_max_function` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_evaluator.py::test_division_by_zero` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_evaluator.py::test_missing_resolved_input_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_evaluator.py::test_undeclared_input_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_evaluator.py::test_duplicate_input_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_evaluator.py::test_invalid_formula_type_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_evaluator.py::test_invalid_inputs_container_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_evaluator.py::test_float_input_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_evaluator.py::test_empty_formula_inputs` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_evaluator.py::test_unsafe_expressions_rejected[__import__('os')]` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_evaluator.py::test_unsafe_expressions_rejected[revenue.__class__]` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_evaluator.py::test_unsafe_expressions_rejected[revenue[0]]` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_evaluator.py::test_unsafe_expressions_rejected[sum(revenue)]` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_evaluator.py::test_unsafe_expressions_rejected[[x for x in revenue]]` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_evaluator.py::test_3_3_t1_exact_decimal_growth_and_display_rounding` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_evaluator.py::test_exponentiation_cagr_and_negative_base_not_meaningful` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_field_catalogue.py::test_r7_prod_field_catalogue_has_56_fields_across_data_doc_sections` | Unit 3 / R-7 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_field_catalogue.py::test_r7_every_formula_and_policy_field_key_exists_in_field_catalogue` | Unit 3 / R-7 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_field_catalogue.py::test_r7_unknown_key_in_formula_or_policy_raises_catalogue_error` | Unit 3 / R-7 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_field_catalogue.py::test_r7_duplicate_key_in_field_catalogue_raises_catalogue_error` | Unit 3 / R-7 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_funding.py::test_funding_requirement` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_funding.py::test_affordable_lots` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_funding.py::test_affordable_lots_zero_funds` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_funding.py::test_funding_balance_surplus` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_funding.py::test_funding_balance_shortfall` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_funding.py::test_funding_plan_fully_funded` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_funding.py::test_funding_plan_insufficient_funds` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_funding.py::test_invalid_available_amount[available0]` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_funding.py::test_invalid_available_amount[available1]` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_funding.py::test_invalid_available_amount[available2]` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_funding.py::test_float_price_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_funding.py::test_zero_price_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_funding.py::test_invalid_lot_size_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_funding.py::test_boolean_lots_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_funding.py::test_funding_plan_is_immutable` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_funding.py::test_3_10_t1_days_blocked_from_closing_and_allotment_dates` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_funding.py::test_3_10_t2_cost_and_return_match_independent_hand_calculation` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_funding.py::test_3_10_t3_missing_treps_rate_blocks_current_account_line` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_funding.py::test_3_10_t4_stale_gmp_snapshot_flags_rows_stale` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_funding.py::test_3_10_t5_assumptions_list_printed_with_model` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_funding.py::test_3_10_missing_dates_blocks_fd_line_only` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_funding.py::test_3_10_rejects_allotment_before_closing` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_funding.py::test_3_10_rejects_float_rate` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_models.py::test_formula_input_creation` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_models.py::test_formula_definition_creation` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_models.py::test_duplicate_formula_inputs_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_models.py::test_float_rejected_in_eval_result` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_models.py::test_resolved_input_requires_decimal` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_models.py::test_calculated_metric_creation` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_models.py::test_metric_delta` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_reconcile.py::test_metric_identity_ignores_metric_id` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_reconcile.py::test_metric_identity_requires_case_id` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_reconcile.py::test_input_delta_rejects_non_decimal_values` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_reconcile.py::test_reconciliation_report_is_immutable` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_reconcile.py::test_unchanged_metrics` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_reconcile.py::test_changed_metric_detects_exact_decimal_difference` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_reconcile.py::test_added_metric` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_reconcile.py::test_removed_metric` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_reconcile.py::test_input_value_change_is_detected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_reconcile.py::test_input_override_change_is_detected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_reconcile.py::test_input_lineage_change_is_detected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_reconcile.py::test_status_transition_is_detected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_reconcile.py::test_reason_code_change_is_detected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_reconcile.py::test_display_result_change_is_detected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_reconcile.py::test_formula_change_creates_added_and_removed_metrics` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_reconcile.py::test_duplicate_metric_identity_is_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_reconcile.py::test_mixed_case_ids_are_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_reconcile.py::test_invalid_snapshot_type_is_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_reconcile.py::test_invalid_metric_type_is_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_reconcile.py::test_empty_snapshots_produce_empty_report` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_reconcile.py::test_3_12_t1_exact_match_within_tolerance` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_reconcile.py::test_3_12_t2_differs_by_0_01_matches_with_rounding_note` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_reconcile.py::test_3_12_t3_differs_by_0_5_returns_mismatch` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_reconcile.py::test_3_12_t4_reported_none_returns_not_comparable` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_reconcile.py::test_3_12_blocked_metric_returns_blocked` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_reconcile.py::test_3_12_rejects_negative_tolerance_and_float_reported` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_resolver.py::test_all_inputs_resolved_with_lineage` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_resolver.py::test_not_available_returns_missing_input` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_resolver.py::test_unresolved_conflict_returns_blocked_input` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_resolver.py::test_reviewer_override_is_used` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_resolver.py::test_low_confidence_input_is_preserved` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_resolver.py::test_previous_period_offset_is_forwarded` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_resolver.py::test_missing_repository_record_returns_missing_input` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_resolver.py::test_unknown_field_key_raises_catalogue_error` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_resolver.py::test_float_repository_value_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_resolver.py::test_not_yet_determined_returns_missing_input` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_resolver.py::test_empty_case_id_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_sensitivity.py::test_successful_sensitivity_analysis` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_sensitivity.py::test_revenue_decrease_increases_profit_margin` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_sensitivity.py::test_absolute_sensitivity_change` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_sensitivity.py::test_original_inputs_are_not_mutated` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_sensitivity.py::test_unknown_input_returns_blocked_result` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_sensitivity.py::test_multiple_scenarios` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_sensitivity.py::test_duplicate_scenario_ids_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_sensitivity.py::test_invalid_change_type_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_sensitivity.py::test_non_decimal_change_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_sensitivity.py::test_invalid_inputs_type_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_sensitivity.py::test_invalid_scenarios_type_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_sensitivity.py::test_zero_baseline_percentage_impact_is_none` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_sensitivity.py::test_scenario_rejects_non_finite_change` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_sensitivity.py::test_3_13_t1_tonbo_market_cap_and_pe` | Unit 3 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_sensitivity.py::test_3_13_t2_missing_price_band_returns_blocked` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_sensitivity.py::test_3_13_t3_stale_snapshot_flags_result_stale` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_sensitivity.py::test_3_13_t4_negative_fy26_eps_returns_not_meaningful_row` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_sensitivity.py::test_3_13_positive_interim_eps_never_annualised` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_sensitivity.py::test_3_13_empty_price_list_and_float_rejected` | Unit 3 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_tonbo_golden.py::test_every_catalogued_formula_has_tonbo_golden_entry` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_tonbo_golden.py::test_tonbo_golden_metric_matches_ground_truth[allocation_value-expected_display0]` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_tonbo_golden.py::test_tonbo_golden_metric_matches_ground_truth[anchor_category_shares-expected_display1]` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_tonbo_golden.py::test_tonbo_golden_metric_matches_ground_truth[cagr-expected_display2]` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_tonbo_golden.py::test_tonbo_golden_metric_matches_ground_truth[cash_conversion-expected_display3]` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_tonbo_golden.py::test_tonbo_golden_metric_matches_ground_truth[debt_to_equity-expected_display4]` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_tonbo_golden.py::test_tonbo_golden_metric_matches_ground_truth[ebitda_margin-expected_display5]` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_tonbo_golden.py::test_tonbo_golden_metric_matches_ground_truth[enterprise_value-expected_display6]` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_tonbo_golden.py::test_tonbo_golden_metric_matches_ground_truth[eps_pat_over_post_issue_shares-expected_display7]` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_tonbo_golden.py::test_tonbo_golden_metric_matches_ground_truth[ev_ebitda-expected_display8]` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_tonbo_golden.py::test_tonbo_golden_metric_matches_ground_truth[free_float_offer_basis-expected_display9]` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_tonbo_golden.py::test_tonbo_golden_metric_matches_ground_truth[free_float_policy_basis-expected_display10]` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_tonbo_golden.py::test_tonbo_golden_metric_matches_ground_truth[mf_scheme_count-expected_display11]` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_tonbo_golden.py::test_tonbo_golden_metric_matches_ground_truth[nav_per_share-expected_display12]` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_tonbo_golden.py::test_tonbo_golden_metric_matches_ground_truth[pat_margin-expected_display13]` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_tonbo_golden.py::test_tonbo_golden_metric_matches_ground_truth[pat_margin_on_total_income-expected_display14]` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_tonbo_golden.py::test_tonbo_golden_metric_matches_ground_truth[pe_rhp_diluted_basis-expected_display15]` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_tonbo_golden.py::test_tonbo_golden_metric_matches_ground_truth[pe_working_basis-expected_display16]` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_tonbo_golden.py::test_tonbo_golden_metric_matches_ground_truth[peer_median_pe-expected_display17]` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_tonbo_golden.py::test_tonbo_golden_metric_matches_ground_truth[post_offer_market_cap-expected_display18]` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_tonbo_golden.py::test_tonbo_golden_metric_matches_ground_truth[premium_discount_to_peer-expected_display19]` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_tonbo_golden.py::test_tonbo_golden_metric_matches_ground_truth[price_to_book-expected_display20]` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_tonbo_golden.py::test_tonbo_golden_metric_matches_ground_truth[revenue_growth-expected_display21]` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_tonbo_golden.py::test_tonbo_golden_metric_matches_ground_truth[ronw_average-expected_display22]` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_tonbo_golden.py::test_tonbo_golden_metric_matches_ground_truth[ronw_closing-expected_display23]` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_tonbo_golden.py::test_tonbo_golden_metric_matches_ground_truth[top10_customer_share-expected_display24]` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_tonbo_golden.py::test_tonbo_golden_metric_matches_ground_truth[top5_top10_concentration-expected_display25]` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_tonbo_golden.py::test_tonbo_golden_metric_matches_ground_truth[working_capital_days-expected_display26]` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_tonbo_golden.py::test_tonbo_lower_price_band_working_pe_and_market_cap` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_tonbo_golden.py::test_independent_recompute_agrees_within_0_01` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_v4_remediations.py::test_r9_peer_median_two_peers_even_five_peers_and_excluded_listed` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_v4_remediations.py::test_r9_zero_included_peers_blocks` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_v4_remediations.py::test_r10_synthetic_fixture_labelled_and_verified_json_exists` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_v4_remediations.py::test_r10_citation_guard_fails_on_missing_file_or_page_or_reference_doc` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_v4_remediations.py::test_r10_independent_recompute_works_with_derived_cagr_without_cagr_years` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_v4_remediations.py::test_r11_funding_coverage_lists_unreferenced_and_keeps_all` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/calculation/test_v4_remediations.py::test_r12_cagr_2year_and_3year_spans_and_band_market_cap` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_v4_remediations.py::test_r15_inr_million_normalises_to_crore_keeping_original_lineage` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_v4_remediations.py::test_r15_incompatible_unit_returns_blocked_input` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/calculation/test_v4_remediations.py::test_r16_nav_per_share_mismatch_raises_reconciliation_item` | Unit 3 / v4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/ingestion/test_quarantine.py::test_6_7_t1_quarantine_sheet_persists_and_audits` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_quarantine.py::test_6_7_t2_quarantine_sheet_is_idempotent_and_confirmable` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_quarantine.py::test_6_7_t3_rejects_blank_inputs` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_quarantine.py::test_6_7_t4_rejects_non_excel_and_missing_document` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_quarantine.py::test_6_7_t5_read_office_document_skips_quarantined_sheet` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_service.py::test_6_3_t1_upload_rhp_records_checksum_and_audit` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_service.py::test_6_3_t2_same_file_again_is_duplicate` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_service.py::test_6_3_t3_edited_file_same_name_creates_version_2` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_service.py::test_6_3_t4_db_failure_removes_stored_file` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_service.py::test_6_3_t5_ingested_at_is_utc` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_service.py::test_6_6_t1_text_layer_pdf_is_pdf_text` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_service.py::test_6_6_t2_blank_pdf_is_pdf_scanned` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_service.py::test_6_6_t3_truncated_pdf_raises_and_flags_unreadable` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_service.py::test_6_6_t4_xlsx_kind` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_snapshots.py::test_6_4_t1_valid_snapshot_stores_retrieved_at_distinct_from_ingested_at` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_snapshots.py::test_6_4_t2_missing_retrieved_at_rejected` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_snapshots.py::test_6_4_t3_future_retrieved_at_rejected` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_snapshots.py::test_6_4_t4_naive_retrieved_at_rejected` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_snapshots.py::test_6_5_t1_age_equal_to_limit_is_not_stale` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_snapshots.py::test_6_5_t2_one_second_past_limit_is_stale` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_snapshots.py::test_6_5_t3_missing_retrieved_at_rejected` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_storage.py::test_6_2_t1_save_returns_path_and_file_exists` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_storage.py::test_6_2_t2_path_traversal_name_rejected` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_storage.py::test_6_2_t3_saving_same_path_twice_raises` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_storage.py::test_6_2_t4_open_returns_identical_bytes` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_validators.py::test_6_1_t1_valid_rhp_pdf_ok` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_validators.py::test_6_1_t2_pdf_extension_with_png_bytes_rejected` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_validators.py::test_6_1_t3_file_over_limit_rejected` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_validators.py::test_6_1_t4_missing_version_date_and_owner_reports_both` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_validators.py::test_6_1_t5_rating_rationale_without_license_flag_rejected` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_validators.py::test_6_1_t6_expected_working_forces_reference_only` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_validators.py::test_6_1_t7_infected_scan_rejected_and_nothing_stored` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/ingestion/test_validators.py::test_6_1_t8_source_owner_not_in_controlled_list_rejected` | Unit 6 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/parsing/test_office_reader.py::test_7_12_t1_read_office_document_pptx_extracts_tables_and_footnotes` | Unit 7 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/parsing/test_office_reader.py::test_7_12_t2_read_office_document_wires_directly_into_parse_exposure_summary` | Unit 7 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/parsing/test_office_reader.py::test_7_12_t3_read_office_document_docx` | Unit 7 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/parsing/test_office_reader.py::test_7_12_t4_read_office_document_xlsx_avoids_sci_notation_and_flags_uncached_formulas` | Unit 7 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/parsing/test_office_reader.py::test_7_12_t5_read_office_document_rejects_non_office_document` | Unit 7 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/parsing/test_pdf_and_ocr.py::test_7_1_t1_extract_page_texts_and_printed_labels` | Unit 7 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/parsing/test_pdf_and_ocr.py::test_7_1_t2_missing_corrupt_and_encrypted_pdfs_raise_extraction_error` | Unit 7 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/parsing/test_pdf_and_ocr.py::test_7_2_t1_find_scanned_pages_detects_short_and_non_word_pages` | Unit 7 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/parsing/test_pdf_and_ocr.py::test_7_3_t1_render_page_image_full_and_clipped` | Unit 7 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/parsing/test_pdf_and_ocr.py::test_7_4_t1_ocr_page_handles_missing_and_available_engine` | Unit 7 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/parsing/test_readers_document_types.py::test_7_8_t1_parse_anchor_allocation_recomputes_percentages` | Unit 7 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/parsing/test_readers_document_types.py::test_7_8_t2_parse_anchor_allocation_mismatch_raises_conflict` | Unit 7 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/parsing/test_readers_document_types.py::test_7_9_t1_parse_nse_issue_info_extracts_fields_and_staleness` | Unit 7 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/parsing/test_readers_document_types.py::test_7_9_t2_parse_nse_issue_info_errors` | Unit 7 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/parsing/test_readers_document_types.py::test_7_9_t3_parse_post_anchor_reconciles_and_detects_conflict` | Unit 7 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/parsing/test_readers_document_types.py::test_7_10_t1_parse_price_band_ad_verified_and_placeholder` | Unit 7 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/parsing/test_readers_document_types.py::test_7_11_t1_parse_rating_rationale_respects_license_guard` | Unit 7 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/parsing/test_tables_index_sections.py::test_7_5_t1_extract_tables_line_strategy_and_empty_narrative` | Unit 7 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/parsing/test_tables_index_sections.py::test_7_5_t2_quality_score_penalizes_ragged_and_mixed_columns` | Unit 7 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/parsing/test_tables_index_sections.py::test_7_6_t1_build_page_index_persists_partial_and_is_idempotent` | Unit 7 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/parsing/test_tables_index_sections.py::test_7_6_t2_build_page_index_with_custom_ocr_completes` | Unit 7 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/parsing/test_tables_index_sections.py::test_7_7_t1_locate_sections_toc_keyword_and_missing` | Unit 7 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_bank_holding.py::test_4_7_t1_25x_holding_0_5935_passes` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_bank_holding.py::test_4_7_t2_14x_holding_1_0599_fails` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_bank_holding.py::test_4_7_t3_exactly_1_00_percent_strict_less_than_fails` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_bank_holding.py::test_4_7_t4_no_multiples_entered_blocks` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_bank_holding.py::test_4_7_t5_worst_case_across_25x_and_50x_and_failing_range` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_concentration.py::test_4_8_t1_25x_returns_23_80_passes` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_concentration.py::test_4_8_t2_11_9x_boundary_50_00_passes` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_concentration.py::test_4_8_t3_11_8x_exceeds_50_fails` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_concentration.py::test_4_8_t4_existing_group_allotment_30_cr_at_25x_fails` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_concentration.py::test_4_8_t5_no_multiple_blocks` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_free_float.py::test_4_6_t1_lock_in_available_and_21_25_percent_passes` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_free_float.py::test_4_6_t2_9_99_percent_fails` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_free_float.py::test_4_6_t3_lock_in_missing_blocks_policy_basis_shows_reference_21_25` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_free_float.py::test_4_6_t4_sme_threshold_20_percent` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_free_float.py::test_r13_missing_lock_in_field_gives_manual_review_and_blocked_policy_line` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_manual_conditions.py::test_4_10_t1_all_manual_items_listed_with_prompts` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_manual_conditions.py::test_4_10_t2_reviewer_resolution_updates_status_and_lineage` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_manual_conditions.py::test_4_10_t3_unresolved_item_keeps_automated_conclusion_blocked` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_manual_conditions.py::test_4_10_t4_sme_years_differ_from_mainboard` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_market_cap.py::test_4_4_t1_floor_and_cap_pass` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_market_cap.py::test_4_4_t2_floor_exactly_2000_passes` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_market_cap.py::test_4_4_t3_floor_below_and_cap_above_returns_conditional` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_market_cap.py::test_4_4_t4_price_band_not_yet_determined_blocks` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_market_cap.py::test_4_4_stale_snapshot_flags_result_and_both_fail_raises_breach` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_profitability.py::test_4_5_t1_three_positive_years_pass_with_stub_flag` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_profitability.py::test_4_5_t2_one_year_zero_fails` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_profitability.py::test_4_5_t3_tech_led_passes_two_year_with_fy24_negative` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_profitability.py::test_4_5_t4_fy24_not_available_blocks` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_profitability.py::test_4_5_t5_sme_regime_uses_two_years` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_profitability.py::test_r5_dynamic_fy25_to_fy27_uses_those_years` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_profitability.py::test_r5_fewer_than_n_years_blocks_naming_missing_periods` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_profitability.py::test_r5_stub_period_ignored_from_annual_test_but_flagged` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_profitability.py::test_r5_tonbo_fy24_fy26_passes_with_canonical_key` | Unit 4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/policy/checks/test_rating.py::test_4_3_t1_bbb_plus_stable_issuer_rating_passes` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_rating.py::test_4_3_t2_bbb_minus_stable_boundary_passes` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_rating.py::test_4_3_t3_bbb_minus_negative_fails` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_rating.py::test_4_3_t4_bb_plus_stable_fails` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_rating.py::test_4_3_t5_rating_kind_unstated_returns_manual_review_with_quote` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_rating.py::test_4_3_t6_rating_document_absent_blocks` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_rating.py::test_4_3_unparseable_rating_returns_manual_review` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_stop_loss.py::test_4_9_t1_band_665_to_700_computes_33_25_and_35_00` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_stop_loss.py::test_4_9_t2_status_conditional_with_assumption_text` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_stop_loss.py::test_4_9_t3_price_band_missing_blocks` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/checks/test_stop_loss.py::test_4_9_reviewer_override_marks_manual_review` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_approval_route.py::test_4_13_t1_mainboard_approval_route` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_approval_route.py::test_4_13_t2_sme_approval_route` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_approval_route.py::test_4_13_t3_output_never_sets_approval_status` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_approval_route.py::test_4_13_missing_regime_returns_blocked` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_context.py::test_r8_build_evaluation_context_from_fixture_store` | Unit 4 / R-8 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/policy/test_context.py::test_r8_missing_or_blocked_metric_stays_missing_in_context_not_zero` | Unit 4 / R-8 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/policy/test_exposure_loader.py::test_4_11_t1_exposure_summary_fixture` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_exposure_loader.py::test_4_11_t2_empty_rows_ignored_not_zero_filled` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_exposure_loader.py::test_4_11_t3_derived_net_worth_about_20470_labelled_derived` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_exposure_loader.py::test_4_11_t4_missing_footnote_raises_extraction_error` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_exposure_loader.py::test_4_11_t5_net_worth_vs_derived_conflict_exception` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_exposure_loader.py::test_4_11_unknown_layout_raises_extraction_error` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_limits.py::test_4_12_t1_net_worth_limits_calculation` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_limits.py::test_4_12_t2_paid_up_capital_and_reserves_regulatory_limits` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_limits.py::test_4_12_t3_total_equals_limit_passes_with_zero_headroom` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_limits.py::test_4_12_t4_thin_headroom_20_20_flagged` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_limits.py::test_4_12_t5_net_worth_missing_blocks_dependent_limits` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_limits.py::test_4_12_t6_breach_returns_fail_and_raises_policy_breach` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_limits.py::test_4_12_negative_amount_raises_validation_failed` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_limits.py::test_4_12_sme_uses_1_5_percent_internal_limits` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_limits.py::test_r6_annual_ipo_limit_pass_before_after_headroom` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_limits.py::test_r6_annual_ipo_limit_missing_envelope_blocks` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_limits.py::test_r6_annual_ipo_limit_breach_fails` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_loader.py::test_4_1_t1_valid_locked_policy_loads_and_has_stable_hash` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_loader.py::test_4_1_t2_transcribed_status_rejected_without_allow_draft` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_loader.py::test_4_1_t3_rule_without_clause_ref_or_page_raises_policy_error` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_loader.py::test_4_1_t4_duplicate_rule_id_raises_policy_error` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_loader.py::test_4_1_t5_locked_fixture_has_sme_thresholds_and_all_clause_refs` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_loader.py::test_r4_production_policy_default_load_rejected_until_verified` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_loader.py::test_r4_locked_policy_with_same_transcriber_and_verifier_rejected` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_rule_engine.py::test_4_2_t1_actual_above_threshold_ge_passes` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_rule_engine.py::test_4_2_t2_strict_less_than_equal_boundary_fails` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_rule_engine.py::test_4_2_t3_inclusive_le_equal_boundary_passes` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_rule_engine.py::test_4_2_t4_policy_version_not_confirmed_blocks` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_rule_engine.py::test_4_2_t5_missing_input_blocks_naming_input` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_rule_engine.py::test_4_2_pending_definition_blocks` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_rule_engine.py::test_4_14_t1_tonbo_with_inputs_set` | Unit 4 | Yes | Yes | Yes | Yes | No | passed on unverified fixture |
| `tests/unit/modules/policy/test_rule_engine.py::test_4_14_t2_inputs_absent_blocks_holding_concentration_limits` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_rule_engine.py::test_4_14_t3_draft_policy_blocks_all` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_rule_engine.py::test_4_14_t4_any_blocked_or_manual_review_disables_automated_conclusion` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_rule_engine.py::test_4_14_sme_regime_evaluates_end_to_end` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/policy/test_rule_engine.py::test_r4_demo_unverified_mode_labels_every_row_and_blocks_conclusion` | Unit 4 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/test_config.py::test_1_1_T1_settings_build_and_types` | Unit 1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/test_config.py::test_1_1_T2_llm_enabled_without_key` | Unit 1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/test_config.py::test_1_1_T3_storage_not_writable` | Unit 1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/test_config.py::test_1_1_T4_settings_cached` | Unit 1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/test_config.py::test_r3_default_config_dirs_exist_and_extensions_include_office_and_html` | Unit 1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/test_database.py::test_1_2_T1_normal_request_commits_and_closes` | Unit 1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/test_database.py::test_1_2_T2_exception_rolls_back_and_closes` | Unit 1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/test_database.py::test_1_3_T1_database_available` | Unit 1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/test_database.py::test_1_3_T2_database_unavailable` | Unit 1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/test_ledger_sync.py::test_r14_and_15_8_ledger_row_count_equals_pytest_collected_count` | Unit 15.8 / R-14 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/test_ledger_sync.py::test_r10_ledger_marks_unverified_tonbo_fixture_tests_honestly` | Unit 15.8 / R-14 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/test_main.py::test_1_8_T1_database_up_returns_ready_200` | Unit 1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/test_main.py::test_1_8_T2_database_down_returns_503` | Unit 1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/test_main.py::test_1_8_T3_request_id_header` | Unit 1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/test_main.py::test_1_8_T4_live_endpoint_works_when_database_down` | Unit 1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/test_main.py::test_1_8_T5_storage_unavailable_returns_503` | Unit 1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/test_main.py::test_r1_health_endpoint_db_up_returns_200` | Unit 1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/test_main.py::test_r1_health_endpoint_db_down_returns_503_naming_check` | Unit 1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/test_main.py::test_r1_frontend_app_calls_api_v1_health` | Unit 1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/test_main.py::test_r2_all_app_modules_and_document_libraries_importable` | Unit 1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/extraction/test_extraction_catalogue.py::test_catalogue_metadata_and_hash` | Unit 8 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/extraction/test_extraction_catalogue.py::test_invalid_catalogue[duplicate]` | Unit 8 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/extraction/test_extraction_catalogue.py::test_invalid_catalogue[unit]` | Unit 8 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/extraction/test_extraction_catalogue.py::test_invalid_catalogue[category]` | Unit 8 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/extraction/test_extraction_catalogue.py::test_invalid_catalogue[source]` | Unit 8 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/extraction/test_extraction_catalogue.py::test_printed_units_are_preserved` | Unit 8 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/extraction/test_extraction_fallback.py::test_wrapped_text_and_ambiguous_header` | Unit 8 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/extraction/test_extraction_fallback.py::test_no_ground_truth_means_no_accuracy_claim` | Unit 8 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/extraction/test_extraction_service.py::test_empty_case_attempts_fields_and_preserves_runs` | Unit 8 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/extraction/test_llm_route.py::test_llm_guard_and_retry` | Unit 8 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/extraction/test_unit8.py::test_routes_agree` | Unit 8 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/extraction/test_unit8.py::test_reconciliation` | Unit 8 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/extraction/test_unit8.py::test_ambiguous_and_invalid` | Unit 8 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/extraction/test_unit8.py::test_confidence_and_quotes` | Unit 8 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/extraction/test_unit8.py::test_issue_checks` | Unit 8 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/extraction/test_extraction_service.py::test_pdf_routes_persist_cited_value` | Unit 8 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/validation/test_unit9_checks.py::test_hierarchy_and_override` | Unit 9 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/validation/test_unit9_checks.py::test_conflict_keeps_sources_and_suggestion` | Unit 9 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/validation/test_unit9_checks.py::test_same_document_conflicting_values_are_not_selected` | Unit 9 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/validation/test_unit9_checks.py::test_rounding_and_unit_equivalence` | Unit 9 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/validation/test_unit9_checks.py::test_materiality_thresholds` | Unit 9 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/validation/test_unit9_checks.py::test_arithmetic_and_missing_components` | Unit 9 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/validation/test_unit9_checks.py::test_interim_and_basis_flags_do_not_conflict` | Unit 9 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/validation/test_unit9_checks.py::test_plausibility_does_not_correct_values` | Unit 9 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/validation/test_unit9_checks.py::test_price_band_and_share_relations` | Unit 9 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/validation/test_unit9_checks.py::test_snapshot_staleness_boundary_and_filing_exemption` | Unit 9 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/validation/test_unit9_checks.py::test_pat_margin_definition_uses_revenue` | Unit 9 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/validation/test_unit9_checks.py::test_placeholder_is_not_a_numeric_value` | Unit 9 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/validation/test_unit9_service.py::test_validation_preserves_evidence_and_blocks_conflicts` | Unit 9 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/validation/test_reference.py::test_ref_errors_and_clean_reference` | Unit 9 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/validation/test_reference.py::test_stale_price_caption_and_band` | Unit 9 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/validation/test_reference.py::test_duplicate_peer_columns_and_pe_disagreement` | Unit 9 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/validation/test_reference.py::test_director_designation_disagreement` | Unit 9 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/validation/test_reference.py::test_comparison_tolerance_and_units` | Unit 9 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/validation/test_reference.py::test_no_reference_uploaded_returns_no_items` | Unit 9 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/validation/test_reference.py::test_tonbo_style_reference_differences_are_persisted_without_changing_facts` | Unit 9 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/exception_report/test_anchor_panel.py::test_category_and_expiry` | Unit 10 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/exception_report/test_anchor_panel.py::test_mismatched_total` | Unit 10 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/exception_report/test_exception_report_report.py::test_report_groups_and_orders` | Unit 10 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/exception_report/test_exception_report_service.py::test_conflict_remains_open_with_matching_evidence` | Unit 10 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/exception_report/test_exception_report_service.py::test_conflicts_are_never_auto_closed` | Unit 10 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/exception_report/test_exception_report_service.py::test_dedupe_and_audit` | Unit 10 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/exception_report/test_exception_report_service.py::test_missing_field_closes_when_evidence_arrives` | Unit 10 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/exception_report/test_exception_report_service.py::test_resolved_reopens_only_when_inputs_change` | Unit 10 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/exception_report/test_exception_report_service.py::test_unknown_type` | Unit 10 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/exception_report/test_red_flags.py::test_cash_flow_and_missing_inputs` | Unit 10 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/exception_report/test_red_flags.py::test_questions_are_cited_deduplicated_and_capped` | Unit 10 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/generation/excel/test_excel_workbook_unit12.py::test_verifier_missing_executable` | Unit 12 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/generation/excel/test_excel_workbook_unit12.py::test_workbook_sheets_and_hash` | Unit 12 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/review/test_reviewer_workflow.py::test_approval_and_regeneration` | Unit 11 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/review/test_reviewer_workflow.py::test_correction_preserves_original` | Unit 11 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/review/test_reviewer_workflow.py::test_input_validation_and_comment` | Unit 11 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/review/test_reviewer_workflow.py::test_short_reason_and_locked_case` | Unit 11 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/generation/excel/test_excel_workbook_unit12.py::test_tonbo_synthetic_market_cap_formula` | Unit 12 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/review/test_reviewer_workflow.py::test_real_regeneration_creates_new_workbook` | Unit 11 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/generation/note/test_ic_note_unit13.py::test_build_note_registers_outputs` | Unit 13 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/generation/note/test_ic_note_unit13.py::test_document_and_completeness` | Unit 13 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/generation/note/test_ic_note_unit13.py::test_number_guard_and_narrative` | Unit 13 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/generation/note/test_ic_note_unit13.py::test_ofs_payload` | Unit 13 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/generation/note/test_ic_note_unit13.py::test_proposal_reference_arithmetic` | Unit 13 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/generation/note/test_ic_note_unit13.py::test_template_regime_and_order` | Unit 13 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/api/test_case_workflow_api.py::test_case_create_and_read` | Unit 14 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/workflow/test_workflow_pipeline.py::test_active_run_conflict` | Unit 14 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/workflow/test_workflow_pipeline.py::test_failure_blocks_dependents_but_runs_independent` | Unit 14 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/workflow/test_workflow_pipeline.py::test_resume_and_preserve_runs` | Unit 14 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/e2e/test_review_loop.py::test_correction_approval_and_regeneration_preserve_original` | Unit 15 | Yes | Yes | Yes | Yes | No | synthetic / isolated |
| `tests/e2e/test_rubric_gates.py::test_accuracy_reports_altered_value_and_critical_separately` | Unit 15 | Yes | Yes | Yes | Yes | No | synthetic / isolated |
| `tests/e2e/test_rubric_gates.py::test_primary_tonbo_gate_requires_verified_evidence` | Unit 15 | Yes | Yes | Yes | Yes | No | passed on local sources, 80 values; full catalogue incomplete |
| `tests/e2e/test_rubric_gates.py::test_traceability_and_numeric_gate_detect_misses` | Unit 15 | Yes | Yes | Yes | Yes | No | synthetic / isolated |
| `tests/e2e/test_synthetic_sme_outputs.py::test_synthetic_sme_policy_and_outputs` | Unit 15 | Yes | Yes | Yes | Yes | No | synthetic / isolated |
| `tests/integration/test_tonbo_numeric_rubric.py::test_synthetic_tonbo_engine_matches_independent_decimal_recomputation` | Unit 15 | Yes | Yes | Yes | Yes | No | synthetic / isolated |

| `tests/e2e/test_workspace_review_api.py::test_review_api_evidence_resolution_approval_and_regeneration` | Unit 14 / 15 / R / 17 | Yes | Yes | Yes | Yes | No | synthetic / isolated |
| `tests/unit/api/test_workspace_api.py::test_document_upload_duplicate_and_snapshot_timestamp` | Unit 14 / 15 / R / 17 | Yes | Yes | Yes | Yes | No | synthetic / isolated |
| `tests/unit/api/test_workspace_api.py::test_field_evidence_filters_and_correction` | Unit 14 / 15 / R / 17 | Yes | Yes | Yes | Yes | No | synthetic / isolated |
| `tests/unit/api/test_workspace_api.py::test_generate_outputs_and_download` | Unit 14 / 15 / R / 17 | Yes | Yes | Yes | Yes | No | synthetic / isolated |
| `tests/unit/api/test_workspace_api.py::test_inputs_and_approval_lock` | Unit 14 / 15 / R / 17 | Yes | Yes | Yes | Yes | No | synthetic / isolated |
| `tests/unit/api/test_workspace_api.py::test_workspace_empty_and_missing` | Unit 14 / 15 / R / 17 | Yes | Yes | Yes | Yes | No | synthetic / isolated |
| `tests/unit/modules/workflow/test_load_check.py::test_timing_report_records_failure_and_stops` | Unit 14 / 15 / R / 17 | Yes | Yes | Yes | Yes | No | synthetic / isolated |
| `tests/unit/modules/workflow/test_regulatory_stub.py::test_regulatory_check_is_unverified_and_deduplicated` | Unit 14 / 15 / R / 17 | Yes | Yes | Yes | Yes | No | synthetic / isolated |
| `tests/unit/test_tonbo_coverage.py::test_coverage_distinguishes_sample_from_complete_catalogue` | Unit 14 / 15 / R / 17 | Yes | Yes | Yes | Yes | No | synthetic / isolated |

| `tests/unit/test_deliverable_docs.py::test_evaluation_report_matches_cited_sample` | Unit 17 | Yes | Yes | Yes | Yes | No | documentation / isolated |
| `tests/unit/test_deliverable_docs.py::test_third_party_register_covers_direct_dependencies` | Unit 17 | Yes | Yes | Yes | Yes | No | documentation / isolated |

| `tests/unit/modules/extraction/test_extraction_service.py::test_fresh_issue_requires_explicit_cover_disclosure` | Unit 8 / 15 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/test_tonbo_coverage.py::test_approved_findings_preserve_scope_and_calculation` | Unit 15 | Yes | Yes | Yes | Yes | No | documentation / isolated |

| `tests/unit/test_tonbo_coverage.py::test_15_1_matching_value_and_citation` | Unit 15.1 | Yes | Yes | Yes | Yes | No | synthetic / isolated |
| `tests/unit/test_tonbo_coverage.py::test_15_1_equivalent_monetary_units_match` | Unit 15.1 | Yes | Yes | Yes | Yes | No | synthetic / isolated |
| `tests/unit/test_tonbo_coverage.py::test_15_1_wrong_value_period_or_source_is_reported` | Unit 15.1 | Yes | Yes | Yes | Yes | No | synthetic / isolated |
| `tests/unit/test_tonbo_coverage.py::test_15_1_missing_extraction_counts_as_miss` | Unit 15.1 | Yes | Yes | Yes | Yes | No | synthetic / isolated |

| `tests/unit/modules/extraction/test_offer_terms.py::test_price_band_and_employee_terms_are_separate` | Unit 15.1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/extraction/test_offer_terms.py::test_ofs_scenarios_use_full_employee_discount` | Unit 15.1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/extraction/test_offer_terms.py::test_scenarios_block_missing_or_invalid_inputs` | Unit 15.1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/extraction/test_offer_terms.py::test_facility_rating_is_not_an_issuer_rating` | Unit 15.1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/extraction/test_offer_terms.py::test_anchor_allocation_does_not_fill_total_lock_in` | Unit 15.1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/extraction/test_offer_terms.py::test_offer_scenarios_persist_cited_inputs` | Unit 15.1 | Yes | Yes | Yes | Yes | No | unit / isolated |

| `tests/unit/test_tonbo_coverage.py::test_applicability_reports_unverified_periods_without_inventing_values` | Unit 15.1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/test_tonbo_coverage.py::test_applicability_rejects_unknown_or_unexplained_decisions` | Unit 15.1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/test_tonbo_coverage.py::test_anchor_allocation_rows_reject_inconsistent_amounts` | Unit 15.1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/test_tonbo_coverage.py::test_structured_accuracy_requires_values_and_citations` | Unit 15.1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/test_tonbo_coverage.py::test_mandatory_measurement_distinguishes_pending_slots` | Unit 15.1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/extraction/test_offer_terms.py::test_missing_market_evidence_flags_snapshot_without_inventing_value` | Unit 15.1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/extraction/test_offer_terms.py::test_issuer_scope_warning_requires_manual_review` | Unit 15.1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/test_deliverable_docs.py::test_open_exceptions_match_applicability_register` | Unit 15.1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/extraction/test_offer_terms.py::test_scoped_rating_and_anchor_price_do_not_become_issuer_rating` | Unit 15.1 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/e2e/test_review_loop.py::test_correction_recalculates_dependent_financial_metrics` | Unit 15 | Yes | Yes | Yes | Yes | No | focused run / passed |
| `tests/e2e/test_rubric_gates.py::test_excel_recalculation_gate` | Unit 15 | Yes | Yes | Yes | No | No | skipped: LibreOffice unavailable |
| `tests/e2e/test_rubric_gates.py::test_numerical_accuracy_gate_all_catalogued_formulas` | Unit 15 | Yes | Yes | Yes | Yes | No | focused run / passed |
| `tests/e2e/test_rubric_gates.py::test_numerical_accuracy_gate_verified_rhp_values` | Unit 15 | Yes | Yes | Yes | Yes | No | focused run / passed |
| `tests/e2e/test_rubric_gates.py::test_numerical_unit_normalisation_gate` | Unit 15 | Yes | Yes | Yes | Yes | No | focused run / passed |
| `tests/e2e/test_rubric_gates.py::test_traceability_gate_generated_outputs` | Unit 15 | Yes | Yes | Yes | Yes | No | focused run / passed |
| `tests/e2e/test_synthetic_sme_outputs.py::test_synthetic_fixture_has_no_issuer_specific_logic` | Unit 15 | Yes | Yes | Yes | Yes | No | focused run / passed |
| `tests/integration/test_failures.py::test_missing_snapshot_remains_unavailable` | Unit 15 | Yes | Yes | Yes | Yes | No | focused run / passed |
| `tests/integration/test_failures.py::test_narrative_outage_preserves_sourced_facts` | Unit 15 | Yes | Yes | Yes | Yes | No | focused run / passed |
| `tests/integration/test_failures.py::test_unreadable_pdf_reports_unreadable` | Unit 15 | Yes | Yes | Yes | Yes | No | focused run / passed |
| `tests/integration/test_pipeline_tonbo.py::test_concentration_and_holding_boundaries` | Unit 15 | Yes | Yes | Yes | Yes | No | focused run / passed |
| `tests/integration/test_pipeline_tonbo.py::test_financial_traps_do_not_silently_become_facts` | Unit 15 | Yes | Yes | Yes | Yes | No | focused run / passed |
| `tests/integration/test_pipeline_tonbo.py::test_missing_reviewer_inputs_are_blocked` | Unit 15 | Yes | Yes | Yes | Yes | No | focused run / passed |
| `tests/integration/test_pipeline_tonbo.py::test_policy_expected_statuses` | Unit 15 | Yes | Yes | Yes | Yes | No | focused run / passed |
| `tests/unit/core/test_numeric.py::test_numeric_invalid_inputs_and_nil_representation` | Unit 15 | Yes | Yes | Yes | Yes | No | focused run / passed |
| `tests/unit/modules/workflow/test_workflow_pipeline.py::test_policy_uses_case_periods_and_reference_date` | Unit 14 / 15 | Yes | Yes | Yes | Yes | No | unit / isolated |
| `tests/unit/modules/generation/note/test_memo_review_sections.py::test_profile_uses_real_headings_and_preserves_draft_context` | Unit 13 / review | Yes | Yes | Yes | Yes | No | focused run / passed |
| `tests/unit/modules/generation/note/test_memo_review_sections.py::test_unconfirmed_policy_never_displays_final_pass` | Unit 13 / review | Yes | Yes | Yes | Yes | No | focused run / passed |
| `tests/unit/modules/generation/note/test_memo_review_sections.py::test_coverage_requires_profile_evidence_and_distinct_exposures` | Unit 13 / review | Yes | Yes | Yes | Yes | No | focused run / passed |
| `tests/unit/api/test_workspace_api.py::test_verify_unchanged_field_records_review_and_preserves_source` | Unit 11 / review | Yes | Yes | Yes | Yes | No | focused run / passed |

| `tests/unit/modules/generation/note/test_memo_review_sections.py::test_governance_disclosures_keep_roles_and_source_pages` | Unit 13 / review | Yes | Yes | Yes | Yes | No | focused run / passed |
| `tests/unit/modules/generation/note/test_memo_review_sections.py::test_application_funding_and_listing_scenarios_require_evidence` | Unit 13 / review | Yes | Yes | Yes | Yes | No | focused run / passed |

| `tests/unit/api/test_workspace_api.py::test_queued_regeneration_reports_completion_and_failure` | Unit 14 / review | Yes | Yes | Yes | Yes | No | focused run / passed |

| `tests/unit/modules/policy/test_limit_preview.py::test_limit_preview_keeps_scopes_and_missing_inputs_separate` | Unit 4 / review | Yes | Yes | Yes | Yes | No | focused run / passed |

| `tests/unit/api/test_workspace_api.py::test_review_acknowledgements_persist_per_version` | Unit 11 / review | Yes | Yes | Yes | Yes | No | focused run / passed |
