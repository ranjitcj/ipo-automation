# IPO Automation

IPO Automation is a local review workspace for preparing IPO working files and an Investment Approval Note. It uses a React frontend, FastAPI backend and PostgreSQL. Draft values, policy results and generated narratives require human review. Approval of an appraisal version does not authorise an investment.

See [Project readiness](docs/PROJECT_READINESS.md) for the current acceptance status and evidence still required for the Tonbo case.

## Prerequisites

For the recommended Docker backend and local frontend setup, install:

- Git
- Docker Desktop with Docker Compose enabled
- Node.js 22 LTS and npm
- Windows PowerShell 7 or Windows PowerShell 5.1

For running the backend directly on Windows, also install Python 3.11. Local PDF export requires LibreOffice. OCR for scanned documents requires Tesseract with English language data. Docker installs these backend tools in its image.

## 1. Get the project

Open PowerShell and clone the repository, then enter the project directory:

```powershell
git clone <repository-url> ipo-automation
Set-Location .\ipo-automation
```

If the project is already on your computer, use `Set-Location` with its existing folder instead.

## 2. Start PostgreSQL and the backend with Docker

From the project root, build and start the services:

```powershell
docker compose up --build -d
docker compose ps
```

Wait until `postgres` and `backend` show as running and healthy. The backend runs database migrations on startup. Check the API:

```powershell
Invoke-RestMethod http://localhost:8000/api/v1/health/ready
```

The API documentation is at <http://localhost:8000/docs>. The Compose file starts PostgreSQL and the backend. Run the frontend separately in the next step.

## 3. Install and start the frontend

Open a second PowerShell window and go to the project’s frontend folder:

```powershell
Set-Location .\ipo-automation\frontend
npm ci
```

If `frontend/.env` does not exist, create it from the example:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

The example points the frontend to `http://127.0.0.1:8000`. Start Vite:

```powershell
npm run dev
```

Open <http://localhost:5173>. The header should report **Workspace connected**. If you cloned the project to a different folder, the command in step 3 assumes your PowerShell window is still at the repository root. Otherwise, enter the full path to its `frontend` folder.

## 4. Create a case and add source documents

1. Select **New case**.
2. Enter the issuer’s name, offer structure and listing market. Add the issue reference date if known.
3. Enter your reviewer name before uploading or taking review actions.
4. Upload the RHP and relevant public offer documents, such as the price-band advertisement, anchor letter and NSE issue information. Add internal policy or exposure files using their correct internal classification.
5. For market snapshots, select the matching snapshot document type and enter its source label and retrieval timestamp. Add a URL when available.
6. Review each document’s date, source owner and classification. Correct metadata if needed.

Documents and review history belong to a case. Creating another case for the same company starts a separate review.

## 5. Process and review the case

1. Select **Process case** and wait for the automated steps to finish. A run may finish **with issues** when evidence is missing, conflicting or unverified.
2. In **Extracted data**, check each material value against the displayed source page, including its unit and period. Confirm it only after checking the cited evidence. Correct a value if it is wrong.
3. Open **Issues** and resolve source conflicts or record why an item remains open.
4. Open **Calculations & policy** to review formulas, inputs, source links and blocked or provisional policy checks.
5. In **Review**, enter only authorised inputs supported by an approved record. Record the transaction purpose, recommendation and rationale as applicable. Do not use a provisional value as a final policy conclusion.
6. Add a rationale for every critical exception that requires acknowledgement. Save the notes, review the current version and open exceptions, then approve the appraisal version when your review is complete. This records appraisal review and does not approve an investment.
7. Open **Downloads** to retrieve the IC Note, IPO working workbook and exception report. Open **History** to see version and reviewer actions.

Use **Regenerate new version** after changing evidence or reviewer inputs when you need refreshed outputs. Regeneration creates a new draft that needs review. Earlier versions remain available in Downloads and History.

## 6. Optional AI narrative

AI drafting is optional. To enable it for the Docker backend, create a root `.env` file from the example if needed, then add your key and model:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

Set `OPENAI_API_KEY` and, if required, `OPENAI_MODEL`. Then rebuild and restart the backend:

```powershell
docker compose up -d --build backend
```

In the Review tab, enable AI narrative for the case and save the preference. Regenerate the note to apply it. Eligible public RHP facts may be sent to OpenAI. Do not enable this for confidential or restricted source content. API use may incur charges. The AI draft is for review and does not make policy conclusions or investment decisions.

For a locally run backend, set the same variables in `backend/.env` and restart Uvicorn.

## Local backend development without the backend container

Use this option when you want Python hot reload. Keep PostgreSQL in Docker and run the frontend and backend locally.

In a PowerShell window at the repository root, start PostgreSQL:

```powershell
docker compose up -d postgres
docker compose ps
```

Create the backend environment file and storage directory if they do not exist:

```powershell
if (-not (Test-Path .\backend\.env)) { Copy-Item .\backend\.env.example .\backend\.env }
New-Item -ItemType Directory -Force .\backend\storage | Out-Null
```

Open a backend PowerShell window and install dependencies:

```powershell
Set-Location .\ipo-automation\backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m alembic upgrade head
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

If PowerShell blocks virtual environment activation, allow it for this window only, then activate again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

Start the frontend using step 3. The backend’s local `.env` example connects to PostgreSQL on `localhost:5432`.

## Stop and restart

Stop the frontend and a locally run backend with **Ctrl+C** in their terminals. Stop Docker services from the project root:

```powershell
docker compose down
```

Docker named volumes preserve PostgreSQL records and uploaded documents across restarts. To delete those local data volumes as well:

```powershell
docker compose down -v
```

This permanently deletes the local database and stored uploads. Do not use it if you need that data.

## Troubleshooting

### The page says “Workspace unavailable” or “Failed to fetch”

Check service status and backend logs:

```powershell
docker compose ps
docker compose logs --tail 100 backend
docker compose logs --tail 100 postgres
```

Then check <http://localhost:8000/api/v1/health/ready>. Restart the services with `docker compose up -d`. If the backend image or dependencies changed, use `docker compose up -d --build`.

### PostgreSQL is not healthy

Wait for startup and inspect `docker compose logs --tail 100 postgres`. Ensure port 5432 is not already in use. Do not remove the database volume as a first troubleshooting step.

### The frontend cannot reach the API

Check `frontend/.env` and make sure `VITE_API_BASE_URL=http://127.0.0.1:8000`. Restart `npm run dev` after changing the file. Confirm the backend is ready and that port 8000 is available.

### Upload validation fails

Check the selected document type, file extension, document date and required snapshot metadata. Snapshot uploads require a source label and retrieval timestamp. Review the error message in the workspace and backend logs for the rejected field.

### A generated value or section is still missing

The app does not fill unsupported values with guesses. Check that the correct source document is uploaded, then verify or correct the cited extraction. Final offer terms, issuer-level rating applicability and internal limits may require definitive documents or authorised reviewer inputs. Regenerate the draft after updates.

## Developer checks

From `frontend/`, run:

```powershell
npm test
npm run build
```

From `backend/` with the virtual environment active, run:

```powershell
python -m pytest -q
```

The Tonbo acceptance report and current limitations are documented in [Project readiness](docs/PROJECT_READINESS.md) and [Evaluation](docs/EVALUATION.md).

## Local configuration notes

- Compose credentials are for local development only. Change them before any shared deployment.
- Keep `.env` files and real API keys out of Git.
- Docker Compose runs Alembic migrations when the backend starts. The local Python steps run migrations explicitly.
- Full Tonbo acceptance still depends on source verification and authorised inputs. See [Project readiness](docs/PROJECT_READINESS.md).
