"""Central, typed configuration loaded from environment variables / .env."""
from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_DEFAULT_KEY = "dev-only-insecure-secret-change-me-0000000000"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # App
    app_name: str = "Order Management API"
    app_version: str = "1.0.0"
    environment: Literal["dev", "test", "prod"] = "dev"
    debug: bool = False
    docs_enabled: bool = True
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"

    # Database
    database_url: str = "sqlite:///./oms.db"

    # Auth / JWT
    secret_key: str = _INSECURE_DEFAULT_KEY
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    # HTTP hardening
    cors_origins: list[str] = ["http://localhost:3000"]
    allowed_hosts: list[str] = ["*"]
    rate_limit_per_minute: int = 120
    auth_rate_limit_per_minute: int = 10
    max_request_body_bytes: int = 1_000_000

    # Optional seed data (used by scripts/seed.py only)
    seed_admin_email: str | None = None
    seed_admin_password: str | None = None

    @model_validator(mode="after")
    def _enforce_production_safety(self) -> "Settings":
        if self.environment == "prod":
            if self.secret_key == _INSECURE_DEFAULT_KEY or len(self.secret_key) < 32:
                raise ValueError("SECRET_KEY must be a strong random value (>= 32 chars) in prod")
            if self.debug:
                raise ValueError("DEBUG must be false in prod")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
