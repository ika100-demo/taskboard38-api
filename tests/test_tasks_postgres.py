"""Acceptance tests for spec 002: tasks in Postgres, 503 while it is unreachable."""

from __future__ import annotations

import re
import time

import pytest
from fastapi.testclient import TestClient

from taskboard38_api.main import app

UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z$")
FIELDS = {"id", "title", "due_date", "created_at"}
UNAVAILABLE = {"detail": "Task storage is unavailable"}


def _wait_ready(client: TestClient, seconds: float = 10.0) -> int:
    deadline = time.monotonic() + seconds
    status = 0
    while time.monotonic() < deadline:
        status = client.get("/ready").status_code
        if status == 200:
            break
        time.sleep(0.5)
    return status


def test_tasks_survive_restart(database_url: str) -> None:  # AC-002.1
    created = []
    with TestClient(app) as client:
        for title, due in (("A", None), ("B", "2026-12-24"), ("C", None)):
            r = client.post("/tasks", json={"title": title, "due_date": due})
            assert r.status_code == 201
            created.append(r.json())
    with TestClient(app) as client:
        r = client.get("/tasks")
    assert r.status_code == 200
    assert r.json() == created
    assert [t["title"] for t in r.json()] == ["A", "B", "C"]
    stamps = [t["created_at"] for t in r.json()]
    assert stamps == sorted(stamps)


def test_empty_database_gets_schema_and_lists_empty(database_url: str) -> None:  # AC-002.2
    with TestClient(app) as client:
        r = client.get("/tasks")
    assert r.status_code == 200
    assert r.json() == []


def test_create_with_due_date(database_url: str) -> None:  # AC-002.3
    with TestClient(app) as client:
        r = client.post("/tasks", json={"title": "  Buy milk ", "due_date": "2026-12-24"})
    assert r.status_code == 201
    body = r.json()
    assert set(body) == FIELDS
    assert UUID_RE.match(body["id"])
    assert body["title"] == "Buy milk"
    assert body["due_date"] == "2026-12-24"
    assert TS_RE.match(body["created_at"])


def test_create_without_due_date(database_url: str) -> None:  # AC-002.3
    with TestClient(app) as client:
        r = client.post("/tasks", json={"title": "Call Anna"})
    assert r.status_code == 201
    body = r.json()
    assert set(body) == FIELDS
    assert body["title"] == "Call Anna"
    assert body["due_date"] is None
    assert TS_RE.match(body["created_at"])


@pytest.mark.parametrize(
    ("payload", "rule"),
    [
        ({}, "title-required"),
        ({"title": 123}, "title-required"),
        ({"title": ["x"]}, "title-required"),
        ({"title": None}, "title-required"),
        ({"title": ""}, "title-min"),
        ({"title": "   "}, "title-min"),
        ({"title": "x" * 201}, "title-max"),
    ],
)
def test_invalid_title_rejected(database_url: str, payload: dict, rule: str) -> None:  # AC-002.4
    with TestClient(app) as client:
        r = client.post("/tasks", json=payload)
        assert r.status_code == 422
        entries = [e for e in r.json()["detail"] if e["loc"] == ["body", "title"]]
        assert entries
        assert all(e["msg"] for e in entries)
        assert rule in [e.get("rule") for e in entries]
        after = client.get("/tasks")
    assert after.status_code == 200
    assert after.json() == []


@pytest.mark.parametrize("due", ["24.12.2026", "2026-02-30", "2026-12-24T10:00:00"])
def test_invalid_due_date_rejected(database_url: str, due: str) -> None:  # AC-002.4
    with TestClient(app) as client:
        r = client.post("/tasks", json={"title": "Plan", "due_date": due})
        assert r.status_code == 422
        entries = [e for e in r.json()["detail"] if e["loc"] == ["body", "due_date"]]
        assert entries
        assert all(e["msg"] for e in entries)
        after = client.get("/tasks")
    assert after.status_code == 200
    assert after.json() == []


def test_outage_answers_503(postgres, database_url: str) -> None:  # AC-002.5
    with TestClient(app) as client:
        assert client.get("/ready").status_code == 200
        postgres.stop()
        start = time.monotonic()
        r_get = client.get("/tasks")
        assert time.monotonic() - start < 6
        assert r_get.status_code == 503
        assert r_get.json() == UNAVAILABLE
        start = time.monotonic()
        r_post = client.post("/tasks", json={"title": "During outage"})
        assert time.monotonic() - start < 6
        assert r_post.status_code == 503
        assert r_post.json() == UNAVAILABLE
        assert client.get("/ready").status_code == 503
        assert client.get("/health").status_code == 200
        postgres.start()
        assert _wait_ready(client) == 200
        titles = [t["title"] for t in client.get("/tasks").json()]
    assert "During outage" not in titles


def test_recovery_without_restart(postgres, database_url: str) -> None:  # AC-002.6
    with TestClient(app) as client:
        assert client.post("/tasks", json={"title": "Before"}).status_code == 201
        postgres.stop()
        assert client.get("/tasks").status_code == 503
        postgres.start()
        assert _wait_ready(client) == 200
        r_get = client.get("/tasks")
        assert r_get.status_code == 200
        assert [t["title"] for t in r_get.json()] == ["Before"]
        r_post = client.post("/tasks", json={"title": "After"})
        assert r_post.status_code == 201
        assert client.get("/ready").status_code == 200
        assert [t["title"] for t in client.get("/tasks").json()] == ["Before", "After"]
