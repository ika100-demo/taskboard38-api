# Design — 001 Create and list in-memory tasks

## Decisions

- Tasks live in a new package `taskboard38_api/tasks/` (models, store, router) mounted into the existing app with `app.include_router`, so `main.py` only gains one line and later task endpoints have a home.
- The store is a process-local, insertion-ordered list behind a `threading.Lock` (sync endpoints run in FastAPI's thread pool). It is reached only through the dependency `get_task_store()`, so a later durable store replaces one function and tests can swap in a fresh store (AC-001.4, AC-001.7). No ADR: the in-memory store is explicitly temporary (non-goal "durable storage"), the storage decision belongs to a later spec.
- Validation errors use FastAPI's default `422` body (A5), no custom error handler: it already names the field in `loc`.
- `due_date` is validated as a string against `^\d{4}-\d{2}-\d{2}$` and then `date.fromisoformat`, not as a pydantic `date`: pydantic's lax `date` also accepts integers and `"2026-12-24T00:00:00"`, which AC-001.6 rejects.
- `title` uses pydantic `StrictStr` with whitespace stripping and length 1..200 after the strip (A4), so `123`, `""`, `"   "` and 201 characters all fail on `title` (AC-001.5).
- Unknown body fields (`id`, `created_at`) are ignored (pydantic default `extra="ignore"`, A2).
- Smoke tests follow the architect note: the AC-001.1 smoke test is `smoke` + `writes` with a `smoke-<uuid>` title; the AC-001.3 read-only smoke test asserts only `200` and a JSON array.

## Modules

| Module | Responsibility | New / changed |
|---|---|---|
| `src/taskboard38_api/tasks/__init__.py` | package marker, re-exports `router`, `get_task_store` | new |
| `src/taskboard38_api/tasks/models.py` | `TaskCreate` (input, validation), `Task` (output) | new |
| `src/taskboard38_api/tasks/store.py` | `TaskStore` (add, list_all, clear), module instance, `get_task_store()` | new |
| `src/taskboard38_api/tasks/router.py` | `APIRouter` with `POST /tasks`, `GET /tasks` | new |
| `src/taskboard38_api/main.py` | `app.include_router(tasks.router)` | changed |

## Contract

Base path: none (A1). Content type `application/json`. No auth.

### `POST /tasks`

Request body:

| Field | Type | Rules |
|---|---|---|
| `title` | string, required | JSON string only (no number/bool coercion); trimmed of leading/trailing whitespace; 1..200 characters after trimming |
| `due_date` | string or `null`, optional (default `null`) | exactly `YYYY-MM-DD` and a real calendar date; past dates accepted |

Any other field (including `id`, `created_at`) is ignored.

`201 Created`, body: one Task (AC-001.1, AC-001.2):

```json
{"id": "6f1c0b8e-3a52-4c1e-9d3e-2b7f6a1d9c40", "title": "Buy milk", "due_date": "2026-12-24", "created_at": "2026-12-08T10:15:30.123456Z"}
```

| Field | Type | Meaning |
|---|---|---|
| `id` | string | server-assigned UUID4, canonical lowercase hyphenated form |
| `title` | string | the trimmed title |
| `due_date` | string `YYYY-MM-DD` or `null` | as sent |
| `created_at` | string | ISO 8601 UTC with `Z` suffix, microsecond precision (`YYYY-MM-DDTHH:MM:SS.ffffffZ`) |

`422 Unprocessable Entity` (AC-001.5, AC-001.6), FastAPI's standard validation body; nothing is stored:

```json
{"detail": [{"type": "string_too_short", "loc": ["body", "title"], "msg": "...", "input": "", "ctx": {}}]}
```

The offending field is named by `detail[*].loc == ["body", "<field>"]` with `<field>` `title` or `due_date`. Testers assert on `loc` only, never on `type`/`msg` text. A body that is not a JSON object answers `422` with `loc` `["body"]`.

### `GET /tasks`

`200 OK`, body: JSON array of Task objects (same shape and values as returned on creation), oldest first by creation (insertion order), all tasks, no pagination (AC-001.3, A6). Empty store: `[]` (AC-001.4).

### Test seam (for acceptance tests)

```python
from taskboard38_api.tasks.store import TaskStore, get_task_store
app.dependency_overrides[get_task_store] = lambda: fresh   # fresh = TaskStore()
```

A fresh `TaskStore()` is the state of a freshly started service (AC-001.4); replacing it after creating tasks simulates a restart (AC-001.7). `TaskStore.clear()` also exists for resetting the shared instance.

## Data

```python
class TaskStore:
    def add(self, data: TaskCreate) -> Task      # assigns id=uuid4(), created_at=now(UTC); under lock
    def list_all(self) -> list[Task]             # copy, insertion order; under lock
    def clear(self) -> None
_store = TaskStore()
def get_task_store() -> TaskStore: return _store
```

`Task` fields: `id: UUID`, `title: str`, `due_date: date | None`, `created_at: datetime` (tz-aware UTC), serialized as in the contract (`created_at` via a field serializer producing the `Z` form).
