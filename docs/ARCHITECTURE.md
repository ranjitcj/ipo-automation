# IPO automation architecture

The FastAPI application exposes case, document, evidence, calculation, policy, review and output operations under /api/v1. SQLAlchemy stores case records and versioned results. Document files and generated outputs use the configured storage directory and output paths.

The workflow runs INGEST, PARSE, EXTRACT, VALIDATE, CALCULATE, POLICY, REG_CHECK and GENERATE. REVIEW is a human step. Pipeline runs retain stage results and can resume from a selected stage. The regulatory check currently returns UNVERIFIED and prevents an automated conclusion.

The extraction layer uses document-specific readers and a field catalogue. Validation handles conflicts and reference-only documents. The calculation engine uses the formula catalogue and normalized units. Policy evaluation uses versioned YAML rules. Excel and Word generation use stored results and citations. PDF export requires LibreOffice.

The React frontend provides a conditional case review workspace. It uses the case, evidence, review and output APIs. Final acceptance remains gated on the Unit 15 evidence.
