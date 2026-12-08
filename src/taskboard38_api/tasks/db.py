"""Postgres connection pool, schema and error translation for the task store."""

from __future__ import annotations

import os
import threading
from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
import structlog
from psycopg import Connection
from psycopg_pool import ConnectionPool, PoolTimeout

log = structlog.get_logger()

_SCHEMA_LOCK_KEY = 380_002_001

SCHEMA_STATEMENTS: tuple[str, ...] = (
    """CREATE TABLE IF NOT EXISTS tasks (
        seq        bigint GENERATED ALWAYS AS IDENTITY,
        id         uuid PRIMARY KEY,
        title      text NOT NULL CHECK (char_length(title) BETWEEN 1 AND 200),
        due_date   date NULL,
        created_at timestamptz NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS tasks_created_at_seq_idx ON tasks (created_at, seq)",
)

POOL_KWARGS: dict[str, object] = {
    "connect_timeout": 2,
    "options": "-c statement_timeout=3000",
}


class StorageUnavailableError(Exception):
    """The task database cannot be reached."""


_state_lock = threading.Lock()
_pool: ConnectionPool | None = None
_schema_ready = False


def conninfo() -> str:
    """DATABASE_URL (SQLAlchemy-style scheme normalized), else "" for the PG* variables."""
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        return ""
    scheme, sep, rest = url.partition("://")
    if sep and scheme.startswith("postgresql+"):
        return f"postgresql://{rest}"
    return url


def get_pool() -> ConnectionPool:
    """The process pool, created and opened (without waiting) on first use."""
    global _pool  # noqa: PLW0603  # module-level pool by design
    with _state_lock:
        if _pool is None:
            pool = ConnectionPool(
                conninfo(),
                min_size=1,
                max_size=5,
                timeout=3.0,
                reconnect_timeout=5.0,
                open=False,
                check=ConnectionPool.check_connection,
                kwargs=dict(POOL_KWARGS),
            )
            pool.open(wait=False)
            _pool = pool
        return _pool


def ensure_schema(conn: Connection) -> None:
    """Apply the idempotent DDL in one transaction under an advisory lock."""
    global _schema_ready  # noqa: PLW0603  # per-process flag by design
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (_SCHEMA_LOCK_KEY,))
        for statement in SCHEMA_STATEMENTS:
            conn.execute(statement)
    with _state_lock:
        first = not _schema_ready
        _schema_ready = True
    if first:
        log.info("task_schema_applied")


@contextmanager
def connection(timeout: float = 3.0, operation: str = "query") -> Iterator[Connection]:
    """Check out a connection with the schema applied; outages become StorageUnavailableError."""
    try:
        pool = get_pool()
        with pool.connection(timeout=timeout) as conn:
            if not _schema_ready:
                ensure_schema(conn)
            yield conn
    except (psycopg.OperationalError, psycopg.InterfaceError, PoolTimeout) as exc:
        log.warning("task_storage_unavailable", operation=operation, error=type(exc).__name__)
        raise StorageUnavailableError("Task storage is unavailable") from exc


def startup() -> None:
    """Try to open the pool and apply the schema once; never raises."""
    try:
        with connection(operation="startup"):
            pass
    except StorageUnavailableError:
        return


def close() -> None:
    """Close the pool (lifespan shutdown)."""
    with _state_lock:
        pool = _pool
    if pool is not None:
        pool.close()


def reset() -> None:
    """Close and forget the pool and the schema flag (tests)."""
    global _pool, _schema_ready  # noqa: PLW0603  # module-level state by design
    with _state_lock:
        pool, _pool, _schema_ready = _pool, None, False
    if pool is not None:
        pool.close()
