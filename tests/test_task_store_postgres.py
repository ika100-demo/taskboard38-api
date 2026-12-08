"""Integration tests for the Postgres task store (real server via testcontainers)."""

from __future__ import annotations

import time

import pytest

from taskboard38_api.tasks import db
from taskboard38_api.tasks.models import TaskCreate
from taskboard38_api.tasks.store import PostgresTaskStore, StorageUnavailableError
from tests.conftest import PostgresServer


def test_round_trip(database_url: str) -> None:
    store = PostgresTaskStore()
    created = store.add(TaskCreate(title="a", due_date="2026-12-24"))
    plain = store.add(TaskCreate(title="b"))
    listed = store.list_all()
    assert [t.model_dump() for t in listed] == [created.model_dump(), plain.model_dump()]


def test_empty_database_lists_empty(database_url: str) -> None:
    assert PostgresTaskStore().list_all() == []


def test_order_by_created_at_then_seq(database_url: str) -> None:
    store = PostgresTaskStore()
    tasks = [store.add(TaskCreate(title=f"t{i}")) for i in range(5)]
    assert [t.id for t in store.list_all()] == [t.id for t in tasks]


def test_ensure_schema_twice_is_noop(database_url: str) -> None:
    store = PostgresTaskStore()
    task = store.add(TaskCreate(title="a"))
    with db.get_pool().connection() as conn:
        db.ensure_schema(conn)
        db.ensure_schema(conn)
    assert [t.id for t in store.list_all()] == [task.id]


def test_outage_and_recovery(database_url: str, postgres: PostgresServer) -> None:
    store = PostgresTaskStore()
    task = store.add(TaskCreate(title="a"))
    assert store.ping() is True
    postgres.stop()
    try:
        started = time.monotonic()
        with pytest.raises(StorageUnavailableError):
            store.list_all()
        assert time.monotonic() - started < 6.0
        started = time.monotonic()
        with pytest.raises(StorageUnavailableError):
            store.add(TaskCreate(title="b"))
        assert time.monotonic() - started < 6.0
        assert store.ping() is False
    finally:
        postgres.start()
    deadline = time.monotonic() + 10.0
    while not store.ping() and time.monotonic() < deadline:
        time.sleep(0.3)
    assert [t.id for t in store.list_all()] == [task.id]
