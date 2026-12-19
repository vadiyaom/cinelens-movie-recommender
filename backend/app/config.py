from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from dotenv import dotenv_values
from pydantic import BaseModel, Field, SecretStr, field_validator

BACKEND_ROOT = Path(__file__).resolve().parent.parent


def _parse_bool(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _parse_origins(raw: str | None) -> list[str]:
    if not raw:
        return ["http://localhost:5173", "http://127.0.0.1:5173"]
    origins = [item.strip().rstrip("/") for item in raw.split(",") if item.strip()]
    return origins or ["http://localhost:5173"]


def ensure_sslmode_url(url: str) -> str:
    """Enforce sslmode=require or verify-full on Neon PostgreSQL DSNs."""
    cleaned = url.strip()
    if not cleaned:
        return ""
    parsed = urlparse(cleaned)
    query_pairs = dict(parse_qsl(parsed.query, keep_blank_values=True))
    sslmode = query_pairs.get("sslmode", "").lower()
    if sslmode in {"disable", "allow", "prefer"}:
        raise ValueError("Neon PostgreSQL connections require sslmode=require or verify-full.")
    if not sslmode:
        query_pairs["sslmode"] = "require"
        parsed = parsed._replace(query=urlencode(query_pairs))
    return urlunparse(parsed)


class Settings(BaseModel):
    app_env: str = "development"
    app_version: str = "1.0.0"
    log_level: str = "INFO"

    allowed_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    # Feature flags
    enable_db: bool = False
    enable_pg_trgm: bool = False
    enable_pgvector: bool = False
    enable_auth: bool = False

    # Artifact location
    artifacts_dir: Path = BACKEND_ROOT / "artifacts"

    # External metadata providers (OMDb primary + optional Fanart.tv posters)
    omdb_api_key: SecretStr | None = None
    fanart_api_key: SecretStr | None = None
    metadata_cache_max_size: int = 2000
    metadata_cache_ttl_seconds: int = 86400
    metadata_concurrency_limit: int = 6
    metadata_connect_timeout_seconds: float = 3.0
    metadata_read_timeout_seconds: float = 5.0

    # Neon PostgreSQL dual connection config (SecretStr prevents accidental logging)
    database_url_pooled: SecretStr | None = None
    database_url_direct: SecretStr | None = None
    db_pool_min_size: int = 0
    db_pool_max_size: int = 5
    db_pool_max_idle_seconds: float = 60.0
    db_wake_retry_attempts: int = 2

    # v2 Auth config
    auth_secret_key: SecretStr = SecretStr("dev-only-change-before-enabling-auth")
    auth_token_ttl_minutes: int = 10080

    @field_validator("metadata_cache_max_size")
    @classmethod
    def _validate_cache_size(cls, value: int) -> int:
        return max(50, min(20000, value))

    @field_validator("db_pool_min_size")
    @classmethod
    def _validate_min_size(cls, value: int) -> int:
        return max(0, min(5, value))

    @field_validator("db_pool_max_size")
    @classmethod
    def _validate_max_size(cls, value: int) -> int:
        return max(1, min(20, value))

    @classmethod
    def from_env(cls) -> "Settings":
        dotenv_path = BACKEND_ROOT / ".env"
        if dotenv_path.exists():
            # Fill missing or empty process env vars from .env without overriding non-empty container secrets.
            for key, value in dotenv_values(dotenv_path=dotenv_path).items():
                if value is not None and not os.getenv(key, "").strip():
                    os.environ[key] = value

        raw_artifacts = os.getenv("ARTIFACTS_DIR", "artifacts").strip() or "artifacts"
        artifacts_path = Path(raw_artifacts)
        if not artifacts_path.is_absolute():
            artifacts_path = BACKEND_ROOT / artifacts_path

        omdb_key = os.getenv("OMDB_API_KEY", "").strip()
        fanart_key = os.getenv("FANART_API_KEY", "").strip()
        pooled_raw = os.getenv("DATABASE_URL_POOLED", "").strip()
        direct_raw = os.getenv("DATABASE_URL_DIRECT", "").strip()
        auth_secret = os.getenv("AUTH_SECRET_KEY", "").strip()

        return cls(
            app_env=os.getenv("APP_ENV", "development").strip(),
            app_version=os.getenv("APP_VERSION", "1.0.0").strip(),
            log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper(),
            allowed_origins=_parse_origins(os.getenv("ALLOWED_ORIGINS")),
            enable_db=_parse_bool(os.getenv("ENABLE_DB"), False),
            enable_pg_trgm=_parse_bool(os.getenv("ENABLE_PG_TRGM"), False),
            enable_pgvector=_parse_bool(os.getenv("ENABLE_PGVECTOR"), False),
            enable_auth=_parse_bool(os.getenv("ENABLE_AUTH"), False),
            artifacts_dir=artifacts_path,
            omdb_api_key=SecretStr(omdb_key) if omdb_key else None,
            fanart_api_key=SecretStr(fanart_key) if fanart_key else None,
            metadata_cache_max_size=int(os.getenv("METADATA_CACHE_MAX_SIZE", "2000")),
            metadata_cache_ttl_seconds=int(os.getenv("METADATA_CACHE_TTL_SECONDS", "86400")),
            metadata_concurrency_limit=int(os.getenv("METADATA_CONCURRENCY_LIMIT", "6")),
            metadata_connect_timeout_seconds=float(
                os.getenv("METADATA_CONNECT_TIMEOUT_SECONDS", "3.0")
            ),
            metadata_read_timeout_seconds=float(
                os.getenv("METADATA_READ_TIMEOUT_SECONDS", "5.0")
            ),
            database_url_pooled=SecretStr(ensure_sslmode_url(pooled_raw)) if pooled_raw else None,
            database_url_direct=SecretStr(ensure_sslmode_url(direct_raw)) if direct_raw else None,
            db_pool_min_size=int(os.getenv("DB_POOL_MIN_SIZE", "0")),
            db_pool_max_size=int(os.getenv("DB_POOL_MAX_SIZE", "5")),
            db_pool_max_idle_seconds=float(os.getenv("DB_POOL_MAX_IDLE_SECONDS", "60")),
            db_wake_retry_attempts=int(os.getenv("DB_WAKE_RETRY_ATTEMPTS", "2")),
            auth_secret_key=SecretStr(auth_secret or "dev-only-change-before-enabling-auth"),
            auth_token_ttl_minutes=int(os.getenv("AUTH_TOKEN_TTL_MINUTES", "10080")),
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings.from_env()
