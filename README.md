# IPO Automation

Local IPO review workspace with React, FastAPI and PostgreSQL.

See [project readiness](docs/PROJECT_READINESS.md) for current acceptance status, human approvals and remaining work. The workspace is a conditional preview. The full Unit 15 acceptance gate remains open.

For current setup, review steps and tests, see the [runbook](docs/RUNBOOK.md).

## Prerequisites

- Windows 10/11 with WSL 2 support
- Docker Desktop using the WSL 2 backend
- Python 3.12
- Node.js 22 LTS
- VS Code
- Git

## 1. Start PostgreSQL

From the project root:

```powershell
docker compose up -d postgres
docker compose ps
```

Wait until the postgres service reports healthy.

## 2. Configure and start the backend

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

If PowerShell blocks activation, use this command for the current terminal only:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

Backend checks:
- http://127.0.0.1:8000/
- http://127.0.0.1:8000/docs
- http://127.0.0.1:8000/api/v1/health

## 3. Start the frontend

Open a second PowerShell terminal:

```powershell
cd frontend
Copy-Item .env.example .env
npm install
npm run dev
```

Open http://127.0.0.1:5173

The page should show `Connected` and the API response should report `"database": "connected"`.

## 4. Stop services

Stop the frontend and backend with Ctrl+C in their terminals. Stop PostgreSQL from the project root:

```powershell
docker compose down
```

To remove the local database volume as well (DELETES LOCAL DATABASE DATA):

```powershell
docker compose down -v
```

Do not run the volume deletion command if you need to preserve local data.

## Notes

- The credentials in docker-compose.yml are for local development only.
- Do not commit `.env` files or real API keys.
- Production deployment requires separate infrastructure and operational review.


### Versioned notes and optional AI narrative

Processing a case that already has generated outputs creates the next draft
version. Existing files remain available in Downloads under the version selector.
The Review tab also offers Regenerate new version.

To use optional AI drafting, set OPENAI_API_KEY in the project .env and optionally
set OPENAI_MODEL (default gpt-6.1-terra). Rebuild the backend with
`docker compose up -d --build backend`. For a locally run backend, set the same
variables in backend/.env and restart it.

In Review, open AI narrative settings, choose the option for the case, confirm
the public RHP facts may be sent to OpenAI, and save. Regenerate a new version
to apply the preference. API usage may incur charges. Only eligible public
source facts and general corporate themes are submitted. AI text is labelled
for review and checked for source references and unsupported numbers. Missing
evidence or a failed API request leaves the deterministic draft available.
Policy calculations and investment decisions remain reviewer controlled.
