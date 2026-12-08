"""Unit tests for the in-memory task store."""

from __future__ import annotations

from taskboard38_api.tasks.models import TaskCreate
from taskboard38_api.tasks.store import TaskStore, get_task_store


def test_add_and_order() -> None:
    store = TaskStore()
    first = store.add(TaskCreate(title="a"))
    second = store.add(TaskCreate(title="b", due_date="2026-12-24"))
    assert [t.id for t in store.list_all()] == [first.id, second.id]
    assert first.due_date is None
    assert first.id != second.id
    assert first.created_at <= second.created_at


def test_clear_empties() -> None:
    store = TaskStore()
    store.add(TaskCreate(title="a"))
    store.clear()
    assert store.list_all() == []


def test_list_all_returns_copy() -> None:
    store = TaskStore()
    store.add(TaskCreate(title="a"))
    listed = store.list_all()
    listed.clear()
    assert len(store.list_all()) == 1


def test_ping_is_true() -> None:
    assert TaskStore().ping() is True


def test_get_task_store_is_singleton() -> None:
    assert get_task_store() is get_task_store()
