"""Unit tests for the task models."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError

from taskboard38_api.tasks.models import Task, TaskCreate


@pytest.mark.parametrize("title", [None, 5, ["a"], "", "   ", "a" * 201])
def test_bad_title_rejected(title: Any) -> None:
    with pytest.raises(ValidationError) as exc:
        TaskCreate(title=title)
    assert exc.value.errors()[0]["loc"] == ("title",)


def test_missing_title_rejected() -> None:
    with pytest.raises(ValidationError) as exc:
        TaskCreate.model_validate({})
    assert exc.value.errors()[0]["loc"] == ("title",)


def test_title_200_after_trim_accepted() -> None:
    assert len(TaskCreate(title="  " + "a" * 200 + "  ").title) == 200


@pytest.mark.parametrize(
    "value",
    ["24.12.2026", "2026-02-30", "2026-12-24T10:00:00", "2026-12-24T00:00:00", 20261224, ""],
)
def test_bad_due_date_rejected(value: Any) -> None:
    with pytest.raises(ValidationError) as exc:
        TaskCreate(title="x", due_date=value)
    assert exc.value.errors()[0]["loc"] == ("due_date",)


def test_due_date_valid_and_null() -> None:
    assert TaskCreate(title="x", due_date="2026-12-24").due_date == date(2026, 12, 24)
    assert TaskCreate(title="x", due_date=None).due_date is None
    assert TaskCreate(title="x").due_date is None


def test_extra_fields_ignored() -> None:
    assert TaskCreate.model_validate({"title": "x", "foo": 1}).title == "x"


def test_task_serializes_created_at_utc() -> None:
    task = Task(
        id=uuid4(),
        title="x",
        due_date=None,
        created_at=datetime(2026, 12, 8, 1, 2, 3, 4, tzinfo=UTC),
    )
    dumped = task.model_dump(mode="json")
    assert dumped["created_at"] == "2026-12-08T01:02:03.000004Z"
    assert dumped["due_date"] is None
