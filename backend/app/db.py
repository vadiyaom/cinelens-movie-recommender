from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from app.config import Settings

logger = logging.getLogger(__name__)

try:
    import psycopg
    from psycopg.rows import dict_row
    from psycopg_pool import AsyncConnectionPool

    PSYCOPG_AVAILABLE = True
except ImportError:
    psycopg = None  # type: ignore[assignment]
    dict_row = None  # type: ignore[assignment]
    AsyncConnectionPool = None  # type: ignore[assignment]
    PSYCOPG_AVAILABLE = False


class NeonDatabase:
    """
    Transaction-pooler safe async PostgreSQL client for Neon free tier.
    - Connects exclusively via DATABASE_URL_POOLED (-pooler hostname, SSL/TLS).
    - Keeps min_size=0 and short idle lifetime so Neon scales to zero cleanly.
    - Disables server prepared statements (prepare_threshold=None) for PgBouncer.
    """

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._pool: Any = None
        self.pg_trgm_ready: bool = False
        self.pgvector_ready: bool = False

    @property
    def is_configured(self) -> bool:
        return bool(
            self.settings.enable_db
            and self.settings.database_url_pooled is not None
            and PSYCOPG_AVAILABLE
        )

    @property
    def is_connected(self) -> bool:
        return self._pool is not None

    async def startup(self) -> None:
        if not self.settings.enable_db:
            logger.info("Neon DB disabled via ENABLE_DB=false (running artifact-only v1 mode).")
            return

        if not PSYCOPG_AVAILABLE:
            logger.warning("ENABLE_DB=true but psycopg/psycopg_pool is not installed; continuing without DB.")
            return

        if self.settings.database_url_pooled is None:
            logger.warning("ENABLE_DB=true but DATABASE_URL_POOLED is unset; continuing without DB.")
            return

        dsn = self.settings.database_url_pooled.get_secret_value()
        # Note: "-pooler" transaction pooling cannot hold server-side prepared statements.
        self._pool = AsyncConnectionPool(
            conninfo=dsn,
            min_size=self.settings.db_pool_min_size,
            max_size=self.settings.db_pool_max_size,
            max_idle=self.settings.db_pool_max_idle_seconds,
            timeout=8.0,
            open=False,
            kwargs={
                "prepare_threshold": None,
                "row_factory": dict_row,
                "connect_timeout": 5,
            },
        )
        try:
            await self._pool.open(wait=True, timeout=8.0)
            await self.refresh_extension_flags()
            logger.info(
                "Neon pooled client initialized (pg_trgm=%s, pgvector=%s).",
                self.pg_trgm_ready,
                self.pgvector_ready,
            )
        except Exception as exc:
            logger.warning("Neon DB startup probe failed (%s); graceful fallback active.", type(exc).__name__)

    async def shutdown(self) -> None:
        if self._pool is not None:
            try:
                await self._pool.close()
            except Exception:
                pass
            self._pool = None

    @asynccontextmanager
    async def connection(self) -> AsyncIterator[Any]:
        if self._pool is None:
            raise RuntimeError("Neon connection pool is not initialized.")
        async with self._pool.connection() as conn:
            yield conn

    async def run_query(
        self,
        sql: str,
        params: tuple[Any, ...] | dict[str, Any] | None = None,
        *,
        fetch: str = "all",
    ) -> Any:
        """
        Execute a stateless parameterized query with brief retry/backoff
        to absorb Neon scale-to-zero wake latency (~sub-second).
        """
        if self._pool is None:
            raise RuntimeError("Neon connection pool is unavailable.")

        attempts = max(1, self.settings.db_wake_retry_attempts + 1)
        last_exc: Exception | None = None

        for attempt in range(attempts):
            try:
                async with self._pool.connection() as conn:
                    async with conn.cursor() as cur:
                        await cur.execute(sql, params)
                        if fetch == "one":
                            return await cur.fetchone()
                        if fetch == "all":
                            return await cur.fetchall()
                        return None
            except Exception as exc:
                last_exc = exc
                is_transient = PSYCOPG_AVAILABLE and isinstance(
                    exc, (psycopg.OperationalError, psycopg.InterfaceError, TimeoutError)
                )
                if not is_transient or attempt >= attempts - 1:
                    raise
                await asyncio.sleep(0.35 * (attempt + 1))

        if last_exc is not None:
            raise last_exc
        return None

    async def refresh_extension_flags(self) -> bool:
        """Probe PostgreSQL connectivity and optional pg_trgm/vector extensions."""
        if self._pool is None:
            self.pg_trgm_ready = False
            self.pgvector_ready = False
            return False

        try:
            rows = await self.run_query(
                "SELECT extname FROM pg_extension WHERE extname IN ('pg_trgm', 'vector');",
                fetch="all",
            )
            names = {row["extname"] for row in (rows or [])}
            self.pg_trgm_ready = self.settings.enable_pg_trgm and ("pg_trgm" in names)
            self.pgvector_ready = self.settings.enable_pgvector and ("vector" in names)
            return True
        except Exception as exc:
            logger.warning("Neon DB health probe failed (%s).", type(exc).__name__)
            self.pg_trgm_ready = False
            self.pgvector_ready = False
            return False
