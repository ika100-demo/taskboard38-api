"""Task stores: Postgres-backed (default) and an in-memory double for tests."""

from __future__ import annotations

import threading
from datetime import UTC, datetime
from typing import Protocol
from uuid import uuid4

from .db import StorageUnavailableError, connection
from .models import Task, TaskCreate

__all__ = [
    "PostgresTaskStore",
    "StorageUnavailableError",
    "TaskRepository",
    "TaskStore",
    "get_task_store",
]


class TaskRepository(Protocol):
    """What the HTTP layer needs from a task store."""

    def add(self, data: TaskCreate) -> Task: ...

    def list_all(self) -> list[Task]: ...

    def ping(self) -> bool: ...


_INSERT = "INSERT INTO tasks (id, title, due_date, created_at) VALUES (%s, %s, %s, %s)"
_SELECT = "SELECT id, title, due_date, created_at FROM tasks ORDER BY created_at, seq"


class PostgresTaskStore:
    """Tasks in Postgres; constructing it opens nothing."""

    def add(self, data: TaskCreate) -> Task:
        task = Task(
            id=uuid4(),
            title=data.title,
            due_date=data.due_date,
            created_at=datetime.now(UTC),
        )
        with connection(operation="add") as conn, conn.transaction():
            conn.execute(_INSERT, (task.id, task.title, task.due_date, task.created_at))
        return task

    def list_all(self) -> list[Task]:
        with connection(operation="list") as conn:
            rows = conn.execute(_SELECT).fetchall()
        return [Task(id=row[0], title=row[1], due_date=row[2], created_at=row[3]) for row in rows]

    def ping(self) -> bool:
        try:
            with connection(timeout=2.0, operation="ping") as conn:
                conn.execute("SELECT 1")
        except StorageUnavailableError:
            return False
        return True


class TaskStore:
    """Thread-safe in-memory list of tasks in creation order (test double)."""

    def __init__(self) -> None:
        self._tasks: list[Task] = []
        self._lock = threading.Lock()

    def add(self, data: TaskCreate) -> Task:
        task = Task(
            id=uuid4(),
            title=data.title,
            due_date=data.due_date,
            created_at=datetime.now(UTC),
        )
        with self._lock:
            self._tasks.append(task)
        return task

    def list_all(self) -> list[Task]:
        with self._lock:
            return list(self._tasks)

    def ping(self) -> bool:
        return True

    def clear(self) -> None:
        with self._lock:
            self._tasks.clear()


_store = PostgresTaskStore()


def get_task_store() -> PostgresTaskStore:
    return _store
