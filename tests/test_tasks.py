"""Acceptance tests for spec 001: create and list in-memory tasks."""

from __future__ import annotations

import re
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from taskboard38_api.main import app

UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$")
FIELDS = {"id", "title", "due_date", "created_at"}


@pytest.fixture()
def tasks_client() -> Iterator[TestClient]:
    """A client on a freshly started service (empty store via the seam)."""
    from taskboard38_api.tasks.store import TaskStore, get_task_store

    fresh = TaskStore()
    app.dependency_overrides[get_task_store] = lambda: fresh
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_task_store, None)


def _locs(response) -> list[list]:
    return [e["loc"] for e in response.json()["detail"]]


def test_create_task_with_due_date(tasks_client: TestClient) -> None:  # AC-001.1
    r = tasks_client.post("/tasks", json={"title": "Buy milk", "due_date": "2026-12-24"})
    assert r.status_code == 201
    body = r.json()
    assert set(body) == FIELDS
    assert UUID_RE.match(body["id"])
    assert body["title"] == "Buy milk"
    assert body["due_date"] == "2026-12-24"
    assert TS_RE.match(body["created_at"])


def test_create_task_without_due_date(tasks_client: TestClient) -> None:  # AC-001.2
    r = tasks_client.post("/tasks", json={"title": "Call Anna"})
    assert r.status_code == 201
    body = r.json()
    assert body["title"] == "Call Anna"
    assert body["due_date"] is None


def test_list_tasks_in_creation_order(tasks_client: TestClient) -> None:  # AC-001.3
    created = []
    for title in ("A", "B", "C"):
        r = tasks_client.post("/tasks", json={"title": title})
        assert r.status_code == 201
        created.append(r.json())
    r = tasks_client.get("/tasks")
    assert r.status_code == 200
    assert r.json() == created
    assert [t["title"] for t in r.json()] == ["A", "B", "C"]


def test_list_tasks_empty(tasks_client: TestClient) -> None:  # AC-001.4
    r = tasks_client.get("/tasks")
    assert r.status_code == 200
    assert r.json() == []


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"title": 123},
        {"title": ["x"]},
        {"title": None},
        {"title": ""},
        {"title": "   "},
        {"title": "x" * 201},
    ],
)
def test_invalid_title_rejected(tasks_client: TestClient, payload: dict) -> None:  # AC-001.5
    r = tasks_client.post("/tasks", json=payload)
    assert r.status_code == 422
    assert ["body", "title"] in _locs(r)
    assert tasks_client.get("/tasks").json() == []


def test_title_of_200_chars_accepted(tasks_client: TestClient) -> None:  # AC-001.5
    r = tasks_client.post("/tasks", json={"title": "x" * 200})
    assert r.status_code == 201


@pytest.mark.parametrize("due", ["24.12.2026", "2026-02-30", "2026-12-24T10:00:00"])
def test_invalid_due_date_rejected(tasks_client: TestClient, due: str) -> None:  # AC-001.6
    r = tasks_client.post("/tasks", json={"title": "Plan", "due_date": due})
    assert r.status_code == 422
    assert ["body", "due_date"] in _locs(r)
    assert tasks_client.get("/tasks").json() == []


def test_restart_loses_tasks(tasks_client: TestClient) -> None:  # AC-001.7
    from taskboard38_api.tasks.store import TaskStore, get_task_store

    assert tasks_client.post("/tasks", json={"title": "Before restart"}).status_code == 201
    assert len(tasks_client.get("/tasks").json()) == 1
    restarted = TaskStore()
    app.dependency_overrides[get_task_store] = lambda: restarted
    r = tasks_client.get("/tasks")
    assert r.status_code == 200
    assert r.json() == []
