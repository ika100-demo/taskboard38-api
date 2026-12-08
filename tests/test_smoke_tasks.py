"""Smoke tests for spec 001 (tasks); they reach the service only through SMOKE_BASE_URL."""

from __future__ import annotations

import json
import urllib.request
import uuid

import pytest


@pytest.mark.smoke
@pytest.mark.writes
def test_smoke_create_task(smoke_base_url: str) -> None:  # AC-001.1
    title = f"smoke-{uuid.uuid4()}"
    req = urllib.request.Request(
        smoke_base_url + "/tasks",
        data=json.dumps({"title": title, "due_date": "2026-12-24"}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as response:
        assert response.status == 201
        body = json.load(response)
    assert body["title"] == title
    assert body["due_date"] == "2026-12-24"
    assert uuid.UUID(body["id"])
    assert body["created_at"]


@pytest.mark.smoke
def test_smoke_list_tasks(smoke_base_url: str) -> None:  # AC-001.3
    with urllib.request.urlopen(smoke_base_url + "/tasks", timeout=10) as response:
        assert response.status == 200
        assert isinstance(json.load(response), list)
