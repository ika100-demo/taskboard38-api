"""HTTP routes for tasks."""

from __future__ import annotations

from typing import Annotated

import structlog
from fastapi import APIRouter, Depends

from .models import Task, TaskCreate
from .store import TaskStore, get_task_store

router = APIRouter(tags=["tasks"])
log = structlog.get_logger()


@router.post("/tasks", status_code=201, response_model=Task)
def create_task(
    data: TaskCreate,
    store: Annotated[TaskStore, Depends(get_task_store)],
) -> Task:
    """Create a task."""
    task = store.add(data)
    log.info("task_created", task_id=str(task.id))
    return task


@router.get("/tasks", response_model=list[Task])
def list_tasks(store: Annotated[TaskStore, Depends(get_task_store)]) -> list[Task]:
    """List all tasks, oldest first."""
    return store.list_all()
