# Janavani API Service

FastAPI service backed by PostgreSQL, SQLAlchemy 2.0, and Alembic.

## Endpoints

- `GET /health` and `GET /v1/health`: verifies API and PostgreSQL connectivity.
- `POST /v1/auth/login` and `GET /v1/auth/me`: authenticates fictional demo users (`submitter`, `reviewer`, `admin`).
- `GET /v1/forms` and `GET /v1/forms/{template_id}`: serves shared JSON Schemas from `packages/contracts/forms/`.
- `POST /v1/submissions`: accepts confirmed submissions with `Idempotency-Key` matching `submission_id`, enforcing `(submitter_id, submission_id)` uniqueness in one transaction and returning `409` on payload changes.
- `GET /v1/submissions`, `GET /v1/submissions/{id}`, `POST /v1/submissions/{id}/review`, and `GET /v1/audit-events`: reviewer endpoints returning masked sensitive fields (`survey_number`) and audit history without sensitive values.

## Setup (Windows PowerShell)

```powershell
cd services\api
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:JANAVANI_DATABASE_URL = "postgresql+psycopg://janavani:janavani@localhost:5433/janavani"
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

Run tests against PostgreSQL:

```powershell
.\.venv\Scripts\pytest.exe -q tests
```
