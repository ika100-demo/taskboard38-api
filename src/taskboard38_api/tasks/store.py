"""In-memory task store (state is lost on restart)."""

from __future__ import annotations

import threading
from datetime import UTC, datetime
from uuid import uuid4

from .models import Task, TaskCreate


class TaskStore:
    """Thread-safe list of tasks in creation order."""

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

    def clear(self) -> None:
        with self._lock:
            self._tasks.clear()


_store = TaskStore()


def get_task_store() -> TaskStore:
    return _store
