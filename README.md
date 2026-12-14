# IPO Automation — Milestone 1

Local development foundation for Windows, React, FastAPI and PostgreSQL.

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
- This foundation intentionally does not yet include document ingestion, OpenAI calls, policy rules or production AWS resources.
