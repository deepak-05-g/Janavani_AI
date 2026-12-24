# Local Infrastructure

Docker Compose stack for running PostgreSQL 17, the FastAPI service, and the React Admin Dashboard locally.

## Start PostgreSQL only (for local API development and tests)

```powershell
docker compose -f infra/docker-compose.yml up -d postgres
```

PostgreSQL listens on `localhost:5434` by default (override with `JANAVANI_POSTGRES_PORT`).

## Start full backend + dashboard stack

```powershell
docker compose -f infra/docker-compose.yml up --build
```

- API + OpenAPI docs: `http://localhost:8000/docs`
- Reviewer dashboard: `http://localhost:5173`
