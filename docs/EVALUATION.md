# Evaluation status

## Evidence

The Tonbo gate matched 80 scalar values and 3 structured tables. The structured checks cover anchor category totals, top-five and top-ten allocations, and five listed peers with their price date and financial period. Measured accuracy is 100 percent across these 83 checks.

The extracted catalogue contains 88 field-period slots. One is not applicable. Of the 87 applicable slots, 79 have verified evidence, 6 are pending and 2 require manual review. Verified slot coverage is 90.8 percent. Accuracy is measured for the verified subset. The remaining applicable slots are pending or manual review and are excluded from that accuracy denominator.

Exact critical-key coverage remains 18 of 24 (75 percent). The missing keys are final offer price, final OFS and issue size, total lock-in, and issuer rating and outlook. Indicative terms are recorded separately. The pending market snapshots also require approved timestamps.

The strict UC2_REQUIRE_TONBO=1 mode checks exact critical-key coverage. The test ledger records individual test execution.

The user-approved interpretations are recorded in backend/tests/fixtures/tonbo/approved_findings.json. Price-band endpoints and employee terms are extracted separately. Conditional OFS-only scenarios are calculated from verified inputs; the facility-rating proxy remains separate from directly verified extracted fields. The total locked-in share count and issuer-specific rating remain unverified.

## Open exceptions and review

The eight open items are recorded in [the exception register](tonbo_open_exceptions.json). Four final offer terms await the Prospectus, two market fields await approved timestamped snapshots, and two issuer-rating fields require review. The generated exception report flags missing market snapshots. Facility ratings remain separate from issuer ratings.

The extracted records retain the anchor allocation price and the bank-facility rating and outlook with their source pages. Indicative OFS and total issue size scenarios retain the formula and cited inputs. The scenario checks cover ₹809.483059 and ₹852.092220 crore under full subscription and the stated employee discount.

A reviewer must record a decision and rationale on the rating policy scope. No sign-off has been recorded for Tonbo. The facility rating alone does not establish issuer-policy compliance.

## Acceptance and limitations

| Area | Evidence and remaining work |
|---|---|
| Extraction | 83 of 83 measured checks passed. Full mandatory accuracy remains unmeasured. |
| Numerical accuracy | Independent catalogue recomputation and five verified RHP metrics pass. Excel recalculation requires LibreOffice and was skipped on this host. |
| Traceability | The generated synthetic workbook and note pass the traceability check. Complete Tonbo material-fact traceability remains unconfirmed. |
| Policy | Expected statuses and concentration/holding boundaries pass with hypothetical reviewer inputs. Rating scope requires review and policy confirmation remains outstanding. |
| Completeness | 79 of 87 applicable extracted slots have verified evidence. |
| Review and audit | Reviewer decisions and regenerated outputs require a real review action. |

## Measurements

Run scripts/load_check.py with a local document manifest to produce stage timings and indexed page counts. The recorded RHP-only run indexed 554 pages and took 68.312 seconds. It produced a workbook, a Word note and an exception report. PDF export was unavailable on this host. The manual baseline has not been measured. The recorded RHP-only run is in docs/tonbo_rhp_timing.json.

## Limitations

No automated external regulatory conclusion is available. The synthetic SME fixture provides a limited generalisation check. Full primary-source coverage, complete traceability across generated material facts and deployment verification remain release prerequisites.

## Unit 15 gate results

| Gate | Result | Remaining limitation |
|---|---|---|
| 15.1 | 83/83 measured checks matched | 79/87 applicable slots verified. Six pending, two manual review. |
| 15.2 | Catalogue recomputation and five verified RHP metrics passed | Excel recalculation skipped because LibreOffice was unavailable. |
| 15.3 | Synthetic generated outputs passed traceability checks | Tonbo produced no verified workbook rows or material note facts. Traceability acceptance failed. |
| 15.4 | Policy scenarios and boundaries passed | Reviewer inputs are hypothetical. Rating scope and policy confirmation remain open. |
| 15.5 | Financial trap scenarios passed | Tested with controlled inputs. |
| 15.6 | Reviewer correction and dependent recomputation passed | Full audit integrity acceptance remains unverified. |
| 15.7 | Unreadable PDF, narrative outage and missing snapshot tests passed | Other failure modes remain unverified. |
| 15.8 | Ledger synchronized with 695 collected tests | Numeric statement coverage 100%; calculation 87.12%. Module coverage target remains unmeasured. See [coverage report](unit15_coverage.json). |
| 15.9 | Synthetic SME outputs and policy selection passed | A full held-out IPO remains deferred. |

The focused financial tests were run separately. The local Tonbo pipeline completed without an uncaught exception using eight documents. It produced 80 unverified extracted entries, 70 blocked calculations out of 108, and 24 blocked policy checks. The generated workbook, Word note and exception report were partial. No PDF was generated because LibreOffice was unavailable.

The [Tonbo acceptance report](tonbo_unit15_acceptance.json) records the failed traceability gate. Zero untraced facts is insufficient when there are no verified workbook rows or material note facts. Run the reproducible check with `python scripts/unit15_tonbo_acceptance.py --report docs/tonbo_unit15_acceptance.json` from the repository root. It exits nonzero when traceability acceptance fails.

Complete source validation and reviewer inputs, confirm the policy version, and rerun generation and acceptance. Calculation coverage remains below target and module coverage is unmeasured. Unit 16 remains gated on the outstanding acceptance evidence.
