"""Environment-driven settings for the Janavani API service."""

import os
import secrets
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_contracts_dir() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "packages" / "contracts" / "forms"
        if candidate.is_dir():
            return candidate
    return Path("/app/contracts/forms")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="JANAVANI_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: str = "development"
    database_url: str = ""
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    auth_secret: str = ""
    token_ttl_seconds: int = 43_200
    contracts_dir: Path = Field(default_factory=_default_contracts_dir)
    seed_demo_users: bool = True
    demo_submitter_password: str = "demo-submitter-pass"
    demo_reviewer_password: str = "demo-reviewer-pass"
    demo_admin_password: str = "demo-admin-pass"

    def resolved_secret(self) -> str:
        if self.auth_secret.strip():
            return self.auth_secret.strip()
        if self.env.lower() == "production":
            raise RuntimeError("JANAVANI_AUTH_SECRET must be set in production.")
        # Process-local fallback for development/test only when no secret is provided.
        if not os.environ.get("_JANAVANI_DEV_SECRET"):
            os.environ["_JANAVANI_DEV_SECRET"] = secrets.token_urlsafe(32)
        return os.environ["_JANAVANI_DEV_SECRET"]

    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
