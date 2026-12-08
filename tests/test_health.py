"""Smoke tests for health/ready/ping endpoints."""

from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient

from taskboard38_api.main import app
from taskboard38_api.tasks.store import TaskStore, get_task_store


def test_health_returns_ok(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


class _DownStore:
    def ping(self) -> bool:
        return False


@pytest.fixture()
def override_store() -> Iterator[Callable[[object], None]]:
    def _set(store: object) -> None:
        app.dependency_overrides[get_task_store] = lambda: store

    try:
        yield _set
    finally:
        app.dependency_overrides.pop(get_task_store, None)


def test_ready_with_working_store(
    client: TestClient, override_store: Callable[[object], None]
) -> None:
    override_store(TaskStore())
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}
    assert client.get("/health").status_code == 200


def test_ready_unavailable_when_store_down(
    client: TestClient, override_store: Callable[[object], None]
) -> None:
    override_store(_DownStore())
    response = client.get("/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
    assert client.get("/health").status_code == 200


def test_ping_returns_project_name(client: TestClient) -> None:
    response = client.get("/ping")
    assert response.status_code == 200
    assert response.json() == {"pong": "taskboard38-api"}
