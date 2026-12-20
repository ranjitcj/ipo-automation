# Local runbook

## Start the stack

From the repository root, run:

    docker compose up --build
    docker compose ps

The API documentation is available at http://localhost:8000/docs. The readiness endpoint is http://localhost:8000/api/v1/health/ready.

The backend container runs Alembic migrations at startup. The compose volumes retain database and document data across restarts. Stop the stack with:

    docker compose down

## Local development

Install Python dependencies from backend/requirements.txt in a virtual environment. Configure DATABASE_URL and STORAGE_ROOT for a local PostgreSQL instance and an existing storage directory. From backend:

    python -m alembic upgrade head
    python -m uvicorn app.main:app --reload

For the frontend, run these commands from frontend:

    npm ci
    npm run dev

The frontend defaults to http://127.0.0.1:8000. Set VITE_API_BASE_URL to use another local API address.

## Case workflow

Create a case with POST /api/v1/cases. Upload documents to the case documents endpoint with multipart fields file, metadata (a JSON object) and actor. Snapshot uploads also require source_label and an aware retrieved_at timestamp. Use POST /api/v1/cases/{id}/run and poll the returned run ID. Review fields and evidence, record corrections with reasons, then generate and download outputs.

## Configuration changes

For a policy revision, add a versioned YAML file under backend/app/config_data/policy, update the loader selection and add boundary tests for affected rules. Policy confirmation remains a reviewer input.

For a formula, update backend/app/config_data/formula_catalogue.yaml and its field dependencies, then add independent Decimal recomputation and unit normalization tests.

For a note template, update backend/app/config_data/templates and the corresponding binding in the note renderer. Add tests for section ordering, applicability and grounded content.

## Timing

From the repository root, using the backend virtual environment:

    backend/.venv-unit15/Scripts/python.exe scripts/load_check.py --manifest path/to/manifest.json --report path/to/timing.json

The manifest contains issuer_name, structure, regime and documents. Each document requires path, type, kind and version_date. The script uses a temporary database and temporary output directory. It reports measured stage durations and indexed page count. A manual-draft baseline has not been measured.

## Known limitations

PDF export requires LibreOffice. Scanned-page OCR requires Tesseract with English language data. The backend image includes both. Local Python runs require separately installed executables. Full Tonbo mandatory-field ground truth and independent verification are incomplete. The regulatory placeholder requires approved rules and reviewer ownership. Reference files are used for reconciliation only. The review workspace is available as a conditional preview. Final acceptance remains gated on Unit 15. See PROJECT_READINESS.md.

## Review workspace

Start the backend and frontend using the commands above. Select or create a case, enter the reviewer name, upload source documents, and run the pipeline. Open Fields to inspect the cited page and excerpt. Corrections require a reason. Use Exceptions for conflict resolution and Metrics & policy for results. In Review, enter case inputs and record policy confirmation only after reviewing the current version. A separate independent verifier must lock the policy file.

Approve an appraisal version only after reviewing open exceptions. Use regeneration to create a new version and Outputs to download available files. History shows the recorded review events. Missing PDF export is reported as partial output.

## Tonbo acceptance

From the repository root, run:

    backend/.venv-unit15/Scripts/python.exe scripts/unit15_tonbo_acceptance.py --report docs/tonbo_unit15_acceptance.json

A nonzero exit indicates traceability acceptance has not been established. The report distinguishes unverified entries from verified material facts. See PROJECT_READINESS.md for remaining decisions.

## Scanned documents

Rebuild the backend image after the Dockerfile change. For local runs, install Tesseract with English language data and make the executable available on PATH. The page index records OCR failures as partial results. Review OCR-derived figures against the page image before relying on them.
