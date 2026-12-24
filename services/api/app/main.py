"""FastAPI application entrypoint for Janavani AI."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_engine
from .routes import auth, forms, health, submissions
from .seed import ensure_demo_users


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    if settings.database_url:
        engine = get_engine()
        if settings.seed_demo_users and settings.env.lower() != "production":
            with Session(engine) as db:
                try:
                    ensure_demo_users(db, settings)
                except Exception:
                    # Tables may not be migrated yet before Alembic runs.
                    db.rollback()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Janavani AI Demo API",
        version="1.0.0",
        description=(
            "Offline-first agricultural loan, bank account, and agricultural insurance submission "
            "synchronization and reviewer API using fictional demonstration data."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": "http_error", "status_code": exc.status_code, "detail": exc.detail},
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"error": "validation_error", "status_code": 422, "detail": exc.errors()},
        )

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(forms.router)
    app.include_router(submissions.router)
    return app


app = create_app()
