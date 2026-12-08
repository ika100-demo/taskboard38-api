---
spec_id: 001-create-and-list-in-memory-tasks
shape: service-python
spec_hash: 9d64e51ac993
summary: In-memory POST /tasks and GET /tasks with title/due_date validation
tasks:
  - id: t1
    title: Add task models and in-memory store
    files: [src/taskboard38_api/tasks/__init__.py, src/taskboard38_api/tasks/models.py, src/taskboard38_api/tasks/store.py, tests/test_task_models.py, tests/test_task_store.py]
    covers: [AC-001.1, AC-001.2, AC-001.3, AC-001.5, AC-001.6, AC-001.7]
    parallel_safe: true
    depends_on: []
    done: true
  - id: t2
    title: Expose POST /tasks and GET /tasks
    files: [src/taskboard38_api/tasks/router.py, src/taskboard38_api/tasks/__init__.py, src/taskboard38_api/main.py]
    covers: [AC-001.1, AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.6, AC-001.7]
    parallel_safe: false
    depends_on: [t1]
    done: true
---

# Plan — 001 Create and list in-memory tasks

Contract and module layout: [design.md](design.md). Acceptance tests (including the smoke tests for AC-001.1 and AC-001.3) are written by the testers before t1 and are not listed here.

## t1 — Add task models and in-memory store

**Files:** src/taskboard38_api/tasks/__init__.py, src/taskboard38_api/tasks/models.py, src/taskboard38_api/tasks/store.py, tests/test_task_models.py, tests/test_task_store.py
**Covers:** AC-001.1, AC-001.2, AC-001.3, AC-001.5, AC-001.6, AC-001.7
**Goal:** The validated input model, the output model and a thread-safe, insertion-ordered in-memory store reachable through `get_task_store()`, exactly as in design.md "Data".

**Implementation notes:**
- `TaskCreate`: `title: Annotated[StrictStr, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]`; `due_date: str | None = None` with a `field_validator` that requires `^\d{4}-\d{2}-\d{2}$` and `date.fromisoformat`, returning a `date`; extra fields ignored. Type the attribute so mypy strict sees `date | None` after validation (e.g. `Annotated[date | None, BeforeValidator(...)]`).
- `Task`: `id: UUID`, `title: str`, `due_date: date | None`, `created_at: datetime`; `field_serializer("created_at")` emits UTC `YYYY-MM-DDTHH:MM:SS.ffffffZ`.
- `TaskStore` with `add`, `list_all` (returns a copy), `clear`, guarded by `threading.Lock`; `id=uuid4()`, `created_at=datetime.now(UTC)`.
- Module instance `_store` and `get_task_store() -> TaskStore`.
- `tasks/__init__.py`: package docstring only in this task (t2 adds the router re-export).
- Unit tests: model rejects missing/non-string/empty/whitespace/201-char title and the three bad `due_date` examples plus an integer and `"2026-12-24T00:00:00"`; accepts 200 chars after trim and `null`; store keeps order, `clear()` empties, `list_all` copy is not the internal list.

**Done when:** `devbox run test-fast` passes the new unit tests and `devbox run quality` is clean; the HTTP acceptance tests still fail (no route yet).

## t2 — Expose POST /tasks and GET /tasks

**Files:** src/taskboard38_api/tasks/router.py, src/taskboard38_api/tasks/__init__.py, src/taskboard38_api/main.py
**Covers:** AC-001.1, AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.6, AC-001.7
**Goal:** Wire the store into HTTP per the design's contract.

**Implementation notes:**
- `router = APIRouter(tags=["tasks"])`; `POST /tasks` (`status_code=201`, `response_model=Task`) takes `TaskCreate` and `store: Annotated[TaskStore, Depends(get_task_store)]`; `GET /tasks` (`response_model=list[Task]`) returns `store.list_all()`.
- Sync (`def`) handlers; no custom exception handler, FastAPI's default 422 applies.
- Log a structured `task_created` event with `task_id` (never the title).
- `tasks/__init__.py` re-exports `router` and `get_task_store`; `main.py` adds `app.include_router(tasks.router)` after the existing routes.

**Done when:** all acceptance tests for AC-001.1 to AC-001.7 pass, including the smoke tests run in-process, and `devbox run ci` is green.
