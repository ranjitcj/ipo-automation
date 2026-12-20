# Project readiness

The v4 build plan, overview deck and UC2 problem statement were compared with the repository. The workspace is a conditional development preview. Unit 15 has not passed its full acceptance gate. The preview was added to support human review while evidence is outstanding.

## Implemented and checked

- Units 1–14 provide the backend workflow, cited extraction, calculations, policy evaluation, review, generation and API. Focused regression tests cover the current workspace changes.
- Unit 15 has financial fixture gates, a synthetic SME case and a synchronized test ledger. The local Tonbo pipeline completed with exceptions. See [evaluation](EVALUATION.md) and [Tonbo results](tonbo_unit15_acceptance.json).
- Unit 16 has a React review workspace for cases, uploads, pipeline runs, evidence pages, corrections, conflicts, reviewer inputs, policy confirmation, version approval, regeneration, downloads and history. The evidence viewer uses the backend page image. Frontend unit tests and the production build pass. A browser end-to-end review run remains to be verified.
- Unit R provides the planned unverified regulatory placeholder. A full regulatory evaluation remains outside the implemented scope.

## Engineering work remaining

| Area | Next action |
|---|---|
| Tonbo extraction and traceability | Investigate unverified source records and validate the real source evidence. The unreviewed run produced zero verified workbook rows and zero material note facts. |
| Calculations and policy | Resolve missing source and reviewer inputs. The recorded run blocked 70/108 calculations and 24 policy checks. Re-run the pipeline after review. |
| Scanned pages | Rebuild the backend image and verify OCR against real scanned documents. The local regression uses a simulated Tesseract response. |
| Excel and PDF | Run LibreOffice recalculation and PDF export in the deployment environment. Local Excel verification was skipped. |
| Coverage | Increase calculation statement coverage from 87.12% to the plan's 100% target. Measure the 90% modules target. |
| Review and failure acceptance | Complete the remaining Unit 15 evidence and failure-mode checks, and run the browser review loop. |
| Deployment and deliverables | Verify a fresh Compose deployment, migrations and the demo. Produce reviewed sample outputs and measure the manual baseline before claiming time saved. Unit 17.2 was not assessed here. |

## Human decisions and evidence

1. An independent second person checks the policy transcription against the approved extract. Record the real verifier and lock the policy only after verification. The workspace confirmation records a case-specific decision against the current policy hash. It cannot lock a draft policy.
2. A reviewer supplies the proposed investment, oversubscription assumptions, bank net worth, capital and reserves, annual envelope and utilisation where applicable. These are never defaulted.
3. Confirm whether the bank-facility rating satisfies the issuer-rating policy. Keep the two rating fields under manual review until a documented decision or standalone evidence is available.
4. Obtain the final Prospectus or official updates for final offer price, OFS, total issue size and total lock-in. Keep indicative amounts separate. Obtain approved timestamped GMP and subscription snapshots with the required caveats.
5. Review open exceptions, correct values with reasons and approve the appraisal version through the workspace. Approval of a version does not authorize an investment. Formal investment approval remains with the competent authority.
6. Confirm authorised use and classification of source documents. Preserve reference workings and notes as reconciliation material.

## Acceptance

The fixture's 83 measured checks matched, with 79/87 applicable slots verified, six pending and two requiring manual review. Exact critical-key coverage was 18/24. These figures describe the fixture evaluation. They do not establish that the unreviewed pipeline has verified those facts.

Record the results of the real review and rerun the Tonbo acceptance script and relevant gates. Keep Unit 15 and final release acceptance open until the evidence is sufficient. The conditional workspace is available for review during this period.


## IPO limit scope verification

The supplied Equity_Investments_IPO_Extract.pdf, printed page 40 (PDF page 5),
states a 10% single-issue and 15% aggregate net-worth limit for Equity
IPO/FPO/OFS/QIB. Printed page 42 (PDF page 7) separately specifies 1.5% for SME
issues. Tonbo is a Mainboard offer, so the Mainboard rules apply. At the
illustrative net worth of INR 19,626.95 crore, the single-issue limit is
INR 1,962.695 crore. INR 294.40425 crore is the SME calculation.

The policy file remains transcribed until the policy owner validates the
complete applicable version. Reviewer confirmation does not lock the policy.
INR 902.71 crore is the dated capital-market exposure. INR 2,328.84 crore is a
tentative Mainboard pipeline figure and requires a confirmed scope and date
before use in the internal aggregate test. Regulatory equity exposure requires
its own evidence.
