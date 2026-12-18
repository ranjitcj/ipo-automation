# Unit 8 extraction

Load the catalogue with `load_field_catalogue`, then call
`run_extraction(case_id, session=session)` from
`app.modules.extraction.service`. Commit the SQLAlchemy session after the run.
The result includes the run ID, catalogue hash, status counts and critical
missing fields. Each run appends field and candidate rows and an audit event.

The planner defaults to FY24, FY25, FY26 and 3M Jun-26 for financial fields.
Pass `periods` and `max_pages` to change these. It selects matching pages
within the located section. The PDF table and PyMuPDF routes operate on
those pages. Structured source readers supply single-route candidates with
low-confidence flags. Missing evidence is retained as a missing status.
Calculated, policy and reviewer inputs are deferred to their owning units.

The optional LLM adapter is disabled by default. It accepts an injected
client and only permits explicitly identified public RHP pages. Its prompt
is versioned under `prompts/`. It is not invoked by the deterministic service.

## Verification

Run `python -m pytest tests/unit/modules/extraction` from `backend`.
The Tonbo verified ground-truth file is currently empty. Populate it from
primary documents with the existing citation loader before measuring accuracy.
`measure_accuracy` compares values, units, periods and PDF pages. No accuracy
percentage is reported for an empty fixture.

The catalogue remains provisional pending the Detailed Data Document.
Offer-category checks require the corresponding share-count fields to be
available. Detailed offer dimensions and all statement line items still need
the primary documents and catalogue confirmation.
