# Design — 002 Keep tasks in Postgres and answer 503 while the database is unreachable

## Decisions

- **Driver: psycopg 3 (`psycopg[binary]`) with `psycopg-pool`, plain SQL, no ORM.** One table and two queries do not justify SQLAlchemy; the binary wheel ships libpq for amd64 and arm64, so the slim image needs no system packages. The handlers stay sync (`def`), matching the sync pool. ADR (outlives the feature, also covers the schema decision below): to be created with `cplat adr add postgres-task-storage --decision "Tasks are stored in Postgres through psycopg 3 and psycopg-pool with plain SQL; the API owns its schema as idempotent DDL applied at startup and on first use"`.
- **The API owns its schema as idempotent DDL, not Alembic** (spec note "created or migrated at startup, idempotent"; AC-002.2). `tasks/db.py` keeps an ordered tuple of `CREATE ... IF NOT EXISTS` statements and runs them in one transaction under `pg_advisory_xact_lock`, so two replicas starting at once do not race. A later change to the table appends statements; Alembic is introduced only when a migration cannot be written idempotently.
- **Startup never fails on the database** (spec note; AC-002.5). The FastAPI lifespan opens the pool with `open(wait=False)` and tries the schema once; a failure is logged as `task_storage_unavailable` and the app starts anyway. Until the schema has been applied once per process, every store call and `/ready` first apply it, so a database that appears later is set up without a restart (AC-002.6).
- **Timeouts from the contract:** connect timeout 2 s (`connect_timeout=2`), statement timeout 3 s (`options="-c statement_timeout=3000"`), pool checkout timeout 3 s (`timeout=3.0`); `/ready` checks out with a 2 s timeout. A request against a dead database therefore answers `503` after about 3 s, inside the 6 s of AC-002.5.
- **Recovery without restart through the pool** (AC-002.6): `check=ConnectionPool.check_connection` discards dead connections on checkout, and `reconnect_timeout=5.0` keeps the pool's background reconnect backoff short, so the first requests after the database is back get fresh connections.
- **Connection settings:** `DATABASE_URL` when set, otherwise the empty conninfo `""`, which makes libpq read `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD` (spec "Provided by the system"). A SQLAlchemy-style scheme (`postgresql+psycopg://`) is normalized to `postgresql://`. The URL and password are never logged.
- **Storage failures are one exception.** `psycopg.OperationalError`, `psycopg.InterfaceError` and `psycopg_pool.PoolTimeout` become `StorageUnavailableError`; an app-level handler turns it into `503 {"detail": "Task storage is unavailable"}` (AC-002.5). Other database errors stay `500`, because they are bugs, not outages. A create runs in one transaction, so a failure stores nothing.
- **The store stays behind `get_task_store()`** (the seam of spec 001). It now returns the Postgres store. The in-memory `TaskStore` stays as a test double with the same interface (`add`, `list_all`, `ping`), so spec 001's tests, the contract check and the health tests run without a database. `/ready` asks the same dependency (`store.ping()`), so tests override readiness and storage in one place.
- **Order is `created_at`, then an identity column `seq`**, so two tasks created in the same microsecond still list in creation order (AC-002.1). `id` and `created_at` are assigned by the API before the insert, so the stored values equal the values returned on creation.
- **`rule` ids on title errors** (contract "Errors", AC-002.4): a `RequestValidationError` handler keeps FastAPI's default body and adds `rule` to the entries whose `loc` is `["body", "title"]` on `POST /tasks`. All other entries are unchanged.
- **Integration tests use a real Postgres from testcontainers** (`postgres:16-alpine`) rather than SQLite or a fake. Only a real server shows the restart (AC-002.1), the schema creation (AC-002.2) and the outage and recovery (AC-002.5, AC-002.6). Docker is on GitHub-hosted runners and on developer machines (k3d). The template-owned `ci.yml` and the `devbox.json` packages stay untouched. Without Docker, the fixture fails with a clear message and does not skip, because a skipped acceptance test would hide an unbuilt criterion.
- Spec 001's `test_restart_loses_tasks` (AC-001.7) is replaced by AC-002.1. The testers retire it with the acceptance tests of this spec. Coders do not edit `tests/test_tasks.py`.

## Modules

| Module | Responsibility | New / changed |
|---|---|---|
| `src/taskboard38_api/tasks/db.py` | conninfo from env, pool create/open/close/reset, schema DDL + `ensure_schema`, error translation | new |
| `src/taskboard38_api/tasks/store.py` | `TaskRepository` protocol, `StorageUnavailableError`, `PostgresTaskStore`, in-memory `TaskStore` (+ `ping`), `get_task_store()` | changed |
| `src/taskboard38_api/tasks/validation.py` | `add_rule_ids(errors, method, path)`: title error type to contract rule id | new |
| `src/taskboard38_api/tasks/router.py` | annotate the dependency as `TaskRepository` | changed |
| `src/taskboard38_api/tasks/__init__.py` | re-export `StorageUnavailableError`, `TaskRepository`, `add_rule_ids` | changed |
| `src/taskboard38_api/main.py` | lifespan (startup schema attempt, pool close), `/ready` via `store.ping()`, 503 and 422 handlers | changed |
| `tests/conftest.py` | Postgres fixtures, `contract_send` override | changed |
| `docs/env-vars.md` | `DATABASE_URL`, `PG*` | changed |

## Contract

Unchanged from spec 001 except the `rule` key and the `503` answers (system contract, binding). Content type `application/json`, no auth, no base path.

### `POST /tasks`

Request: `{"title": str (required, JSON string, trimmed, 1..200 after trim), "due_date": "YYYY-MM-DD" | null (optional, real calendar date)}`; other fields ignored.

- `201`: Task `{"id": "<uuid4 lowercase>", "title": "<trimmed>", "due_date": "YYYY-MM-DD" | null, "created_at": "YYYY-MM-DDTHH:MM:SS.ffffffZ"}` (AC-002.3).
- `422`: FastAPI's validation body; nothing stored (AC-002.4):

  ```json
  {"detail": [{"type": "string_too_long", "loc": ["body", "title"], "msg": "String should have at most 200 characters", "input": "...", "ctx": {"max_length": 200}, "rule": "title-max"}]}
  ```

  `rule` for entries with `loc == ["body", "title"]`, by pydantic error `type`:

  | `type` | `rule` |
  |---|---|
  | `missing`, `string_type` (not a string, incl. `null`) | `title-required` |
  | `string_too_short` (empty or whitespace only) | `title-min` |
  | `string_too_long` | `title-max` |

  Any other entry (including `["body", "due_date"]` and `["body"]` for a non-object body) has no `rule` key. `loc`, `msg`, `type`, `input`, `ctx` are exactly as FastAPI produces them.
- `503`: `{"detail": "Task storage is unavailable"}` when the database cannot be reached; nothing stored (AC-002.5).

### `GET /tasks`

- `200`: JSON array of Task, all tasks, oldest first by `created_at` (ties by insertion), `[]` when none (AC-002.1, AC-002.2).
- `503`: `{"detail": "Task storage is unavailable"}` (AC-002.5).

### Probes

- `GET /health`: `200 {"status": "ok"}` always, also while the database is down (AC-002.5).
- `GET /ready`: `200 {"status": "ready"}` when the database answers `SELECT 1` within the 2 s checkout and the schema is applied; otherwise `503 {"status": "unavailable"}` (AC-002.5, AC-002.6).

### Logs (structlog, JSON)

- `task_storage_unavailable` (warning): `operation` (`startup` | `add` | `list` | `ping`), `error` (exception class name). Never the URL, password or title.
- `task_schema_applied` (info), once per process.

### Configuration

| Variable | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | unset | libpq URL (`postgresql://user:pass@host:5432/db`); `postgresql+<driver>://` accepted |
| `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD` | unset | used by libpq when `DATABASE_URL` is unset |

### Test seam (for acceptance tests)

`tests/conftest.py` (written by the plan's t2; testers use it and do not edit it) provides:

```python
@pytest.fixture(scope="session")
def postgres() -> PostgresServer: ...
#   .url: str            libpq URL of a testcontainers postgres:16-alpine on a fixed free host port
#   .stop() -> None      stop the server (the port then refuses connections)
#   .start() -> None     start it again on the same port; returns once it accepts connections

@pytest.fixture()
def database_url(postgres, monkeypatch) -> Iterator[str]: ...
#   ensures the server runs, drops table `tasks` (empty database without the API's tables),
#   sets DATABASE_URL, calls taskboard38_api.tasks.db.reset(); after the test resets the pool again
```

The API under test is the real app with no dependency overrides:

```python
with TestClient(app) as client:    # lifespan: startup (schema attempt) ... shutdown (pool closed)
    ...
with TestClient(app) as client:    # a second block with the same DATABASE_URL is a restart (AC-002.1)
    ...
```

Outage and recovery (AC-002.5, AC-002.6): `postgres.stop()` inside the block, then requests answer `503` within 6 s. After `postgres.start()`, the same client gets `200`/`201` and `/ready` gets `200`. Recovery goes through the pool's reconnect, so a test may poll `/ready` for up to 10 s before asserting. The `database_url` fixture always restarts a stopped server for the next test.

The in-memory double for tests without a database is still `app.dependency_overrides[get_task_store] = lambda: TaskStore()`. It answers `ping()` with `True`.

## Data

Table `tasks`, created by `ensure_schema()`:

```sql
CREATE TABLE IF NOT EXISTS tasks (
    seq        bigint GENERATED ALWAYS AS IDENTITY,
    id         uuid PRIMARY KEY,
    title      text NOT NULL CHECK (char_length(title) BETWEEN 1 AND 200),
    due_date   date NULL,
    created_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS tasks_created_at_seq_idx ON tasks (created_at, seq);
```

```python
class TaskRepository(Protocol):
    def add(self, data: TaskCreate) -> Task: ...      # raises StorageUnavailableError
    def list_all(self) -> list[Task]: ...             # ORDER BY created_at, seq; raises StorageUnavailableError
    def ping(self) -> bool: ...                       # never raises

class StorageUnavailableError(Exception): ...

# tasks/db.py
def conninfo() -> str                                 # DATABASE_URL normalized, or ""
def get_pool() -> ConnectionPool                      # lazy: ConnectionPool(conninfo(), min_size=1, max_size=5,
                                                      #   timeout=3.0, reconnect_timeout=5.0, open=False,
                                                      #   check=ConnectionPool.check_connection,
                                                      #   kwargs={"connect_timeout": 2,
                                                      #           "options": "-c statement_timeout=3000"});
                                                      #   then .open(wait=False)
def ensure_schema(conn) -> None                       # advisory xact lock + DDL; sets the module flag
@contextmanager
def connection(timeout: float = 3.0) -> Iterator[Connection]   # pool checkout + ensure_schema once;
                                                      #   translates driver/pool errors to StorageUnavailableError
def startup() -> None                                 # try get_pool + ensure_schema; log, never raise
def close() -> None                                   # close the pool (lifespan shutdown)
def reset() -> None                                   # close + forget pool and schema flag (tests)
```

`get_task_store()` returns one module-level `PostgresTaskStore()`; constructing it opens nothing.
