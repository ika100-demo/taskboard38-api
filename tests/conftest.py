"""Shared pytest fixtures."""

from __future__ import annotations

import importlib
import socket
import time
from collections.abc import Iterator
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient

from scripts.contract_pytest import Send
from taskboard38_api.main import app
from taskboard38_api.tasks.store import TaskStore, get_task_store

_USER = "taskboard"
_PASSWORD = "taskboard"  # noqa: S105  # throwaway test container credential
_DATABASE = "taskboard"
_START_TIMEOUT = 60.0


@pytest.fixture()
def client() -> TestClient:
    """A TestClient for the FastAPI application."""
    return TestClient(app)


@pytest.fixture()
def contract_send() -> Iterator[Send]:
    """Contract cases against the app with an in-memory store (no Docker needed)."""
    app.dependency_overrides[get_task_store] = lambda: TaskStore()
    test_client = TestClient(app)

    def send(endpoint: str, body: dict[str, Any]) -> tuple[int, Any]:
        method, path = endpoint.split(" ", 1)
        response = test_client.request(method, path, json=body)
        try:
            return response.status_code, response.json()
        except ValueError:
            return response.status_code, response.text

    try:
        yield send
    finally:
        app.dependency_overrides.pop(get_task_store, None)


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _postgres_container_class() -> Any:
    """PostgresContainer from the non-deprecated module when it exists."""
    try:
        module = importlib.import_module("testcontainers.community.postgres")
    except ImportError:
        module = importlib.import_module("testcontainers.postgres")
    return module.PostgresContainer


class PostgresServer:
    """A postgres:16-alpine container on a fixed host port that can stop and start."""

    def __init__(self) -> None:
        self.port = _free_port()
        self.url = f"postgresql://{_USER}:{_PASSWORD}@localhost:{self.port}/{_DATABASE}"
        self._container: Any = None

    def _new_container(self) -> Any:
        container_class = _postgres_container_class()
        return container_class(
            "postgres:16-alpine",
            username=_USER,
            password=_PASSWORD,
            dbname=_DATABASE,
        ).with_bind_ports(5432, self.port)

    def start(self) -> None:
        """Start the server; return once it accepts connections.

        The first call creates the container; later calls restart the stopped
        container, so the data survives an outage.
        """
        try:
            if self._container is None:
                self._container = self._new_container()
                self._container.start()
            else:
                self._container.get_wrapped_container().start()
        except Exception as exc:
            raise RuntimeError(
                "Cannot start the Postgres test container; Docker must be "
                f"running for the acceptance tests: {exc}"
            ) from exc
        deadline = time.monotonic() + _START_TIMEOUT
        while True:
            try:
                psycopg.connect(self.url, connect_timeout=1).close()
                return
            except psycopg.OperationalError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(0.2)

    def stop(self) -> None:
        """Stop the server, keeping its data; the port then refuses connections."""
        if self._container is not None:
            self._container.get_wrapped_container().stop()

    def remove(self) -> None:
        """Remove the container for good (session teardown)."""
        if self._container is not None:
            self._container.stop()
            self._container = None

    def is_running(self) -> bool:
        try:
            psycopg.connect(self.url, connect_timeout=1).close()
        except psycopg.OperationalError:
            return False
        return True


@pytest.fixture(scope="session")
def postgres() -> Iterator[PostgresServer]:
    """A Postgres server for the session; fails (never skips) without Docker."""
    server = PostgresServer()
    server.start()
    try:
        yield server
    finally:
        server.remove()


@pytest.fixture()
def database_url(postgres: PostgresServer, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """An empty database for one test, wired through DATABASE_URL."""
    if not postgres.is_running():
        postgres.start()
    with psycopg.connect(postgres.url, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS tasks")
    monkeypatch.setenv("DATABASE_URL", postgres.url)
    from taskboard38_api.tasks import db  # noqa: PLC0415  # absent until built

    db.reset()
    try:
        yield postgres.url
    finally:
        db.reset()
        if not postgres.is_running():
            postgres.start()
