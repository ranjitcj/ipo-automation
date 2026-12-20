# Problem statement alignment

The four-page UC2 problem statement defines five must-have tasks and one review task. The workflow below follows its MVP journey. The system prepares drafts for human review and never executes an investment.

| Stage | Implementation | Evidence still needed |
|---|---|---|
| Ingest | Case documents record type, version, owner, classification, checksum and ingestion time. Timestamped uploads capture retrieval time and source. | Authorised source files and approved market snapshots. |
| Parse | PDF text, tables and page indexing are available. Scanned pages use Tesseract when installed, with partial status on failure. | Rebuild the backend image and verify real scanned ads and policy pages with Tesseract. The OCR regression uses a simulated engine. |
| Extract | Cited fields retain units, periods, source, page, confidence and status. Missing values are flagged. | Tonbo full mandatory-field acceptance remains open. |
| Validate | Source hierarchy, conflicts, staleness, plausibility and reference reconciliation feed exceptions. | Review material conflicts and retain the decision and rationale. |
| Calculate | Decimal calculations and formula lineage feed financial and valuation outputs. | Resolve missing inputs and verify Excel recalculation with LibreOffice. |
| Policy | Versioned checks and limits return statuses and reasons. The workflow uses each case's reporting periods and reference date. | Independent policy verification, case confirmation and reviewer inputs remain required. |
| Generate | Excel, Word/PDF, exceptions and audit history are available. Facts, calculations and narrative are labelled. | Review complete outputs and verify PDF export in the deployment environment. |
| Review | The workspace supports corrections, conflict resolution, version approval, regeneration and history. | An authorised reviewer approves each appraisal version. Formal investment decisions remain outside the system. |

## Acceptance

The problem statement targets 95% mandatory extraction accuracy, 100% numerical accuracy and material-fact traceability, 90% note completeness and 60% draft preparation time reduction. The current fixture results do not establish all these targets. Measure the manual baseline and review actual Tonbo outputs before reporting productivity gains.

See [project readiness](PROJECT_READINESS.md) and [evaluation](EVALUATION.md) for remaining evidence and human decisions.
