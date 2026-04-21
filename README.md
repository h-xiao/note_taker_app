# DealNotes: Investment Team Notes App (MVP)

Local-first web app for an investment team to capture notes, manage weekly agenda items, and generate quarterly portfolio summaries with AI.

## What This MVP Includes
- Note capture for `weekly_generic`, `deal_pipeline`, and `portfolio` categories.
- Note fields: category, date, content, include-in-weekly-agenda flag, and user field.
- Single note capture form supporting typed content and optional file upload.
- File upload supports `.txt`, `.md`, `.docx`, and `.pdf`.
- For scanned PDFs, OCR fallback is attempted (requires Tesseract OCR installed).
- Weekly Agenda View for last 7 days, grouped by category or user.
- Quarterly Portfolio View with per-company quarterly note rollup.
- On-demand AI summary generation (summary text, sentiment, themes, risks).
- Quarterly summary freshness check: if portfolio note IDs for a company/quarter change, saved summary is hidden until regenerated.
- Manage Companies tab with archive/unarchive actions and linked-record warnings.
- Note edit audit log (what changed, when, by whom) with inline history timeline.
- Data persistence in SQL Server (`SQLEXPRESS` / LocalDB compatible).
- Stretch feature included: search, edit, and archive/unarchive notes.

## Tech Stack
- Backend: FastAPI + pyodbc + SQL Server.
- Frontend: React (Vite).
- AI: OpenAI API (`OPENAI_API_KEY`).

## Project Structure
- `backend/app`: API, routes, DB access, AI service.
- `backend/sql`: schema and seed SQL.
- `backend/scripts/init_db.py`: DB initializer.
- `frontend/src`: React UI.

## Local Setup
Prereqs:
- Python 3.11+
- Node.js 20+
- SQL Server (SQLEXPRESS or LocalDB)
- Microsoft ODBC Driver 17 or 18 for SQL Server
- Optional: Tesseract OCR (only needed for scanned/image PDFs)

Quick prep from project root:
```powershell
# Creates missing backend/.env and frontend/.env from .env.example
.\run_local.ps1
```

Optional one-step dependency install:
```powershell
.\run_local.ps1 -InstallDeps
```

Manual dependency install:
```powershell
python -m pip install -r requirements.txt
cd frontend
npm install
cd ..
```

Update `backend/.env` as needed:
- `DB_SERVER=localhost\SQLEXPRESS`
- `DB_DATABASE=notesapp_db`
- `OPENAI_API_KEY=...` (required only for quarterly AI generation)
- `TESSERACT_CMD=...` (optional if Tesseract is not on PATH)

Initialize DB schema (optional seed):
```powershell
python backend/scripts/init_db.py --with-seed
```

Run backend:
```powershell
cd backend
python -m uvicorn app.main:app --reload --port 8000
```

Run frontend in a second terminal:
```powershell
cd frontend
npm run dev
```

App URLs:
- API docs: `http://localhost:8000/docs`
- Frontend: `http://localhost:5173`

## Core API Endpoints
- `POST /api/notes`
- `GET /api/notes`
- `PATCH /api/notes/{id}`
- `GET /api/notes/{id}/history`
- `DELETE /api/notes/{id}` (archive)
- `POST /api/notes/{id}/unarchive`
- `POST /api/notes/upload-text`
- `GET /api/weekly-agenda?group_by=category|user`
- `GET /api/quarterly/{year}/{quarter}/companies/{company_id}`
- `POST /api/quarterly/{year}/{quarter}/companies/{company_id}/generate`
- `GET /api/users`
- `GET /api/companies?company_type=portfolio|deal_pipeline&include_archived=true|false`
- `GET /api/companies/{company_id}/usage`
- `DELETE /api/companies/{company_id}?confirm_linked=true|false` (archive)
- `POST /api/companies/{company_id}/unarchive`

## Assumptions
- No login in v1; user identity is entered as a note field.
- Manual entry and transcript text/file ingestion are supported.
- Note edits require `edited_by_display_name`; each successful edit writes an immutable audit entry.
- File extraction supports `.txt`, `.md`, `.docx`, and `.pdf`.
- PDF extraction attempts native text first, then OCR fallback for scanned PDFs.
- AI summaries are generated on-demand, not scheduled.
- If no `OPENAI_API_KEY` is set, non-AI app flows still work and AI endpoints return a clear error.
- Time/date uses local environment defaults.
- SQL schema is kept Azure SQL-friendly for migration.
- “Delete company” is implemented as archive (soft delete) to preserve history.
- “Delete note” is implemented as archive (soft delete) to preserve history.
- If OCR is required and Tesseract is unavailable, upload returns a setup error.

## Future Enhancements (Deferred)
- Microsoft Teams integration and automatic meeting ingestion.
- Speech-to-text pipeline for audio recordings.
- Scheduled quarterly summary jobs.
- SSO/auth and permission model.
- Additional analytics dashboarding.

## Azure Migration Path (Phase 2)
- Deploy FastAPI backend to Azure App Service.
- Move DB to Azure SQL Database.
- Deploy React frontend to Azure Static Web Apps (or serve built assets from backend).
- Move config into Azure environment variables for DB credentials, OpenAI config, and CORS origins.

DB connection/config is centralized in `backend/app/config.py`, so migration should mostly require environment and deployment changes.

## One-Click Azure Redeploy
Use the root script to redeploy backend + frontend to the existing Azure resources in one command.

Prereqs:
- Azure CLI installed
- Logged in: `az login`
- Existing resources already created (ACR, Container App, Storage, SQL)

From repo root:
```powershell
.\deploy.ps1
```

Useful options:
```powershell
# Only deploy backend image and Container App update
.\deploy.ps1 -SkipFrontend

# Only deploy frontend static site
.\deploy.ps1 -SkipBackend

# Keep current API_CORS_ORIGINS unchanged
.\deploy.ps1 -SkipCors

# Override defaults (if resource names change)
.\deploy.ps1 -ResourceGroup "my-rg" -AcrName "myacr" -ContainerAppName "my-api" -StorageAccountName "mystaticweb"
```
