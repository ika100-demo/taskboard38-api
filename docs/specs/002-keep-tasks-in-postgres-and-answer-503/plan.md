---
spec_id: 002-keep-tasks-in-postgres-and-answer-503
shape: service-python
spec_hash: 65afecac11c5
summary: Postgres-backed task store with self-managed schema, 503 on outage, DB-aware /ready, rule ids on title 422s
tasks:
- id: t1
  title: Add psycopg, psycopg-pool and testcontainers
  files: [pyproject.toml, uv.lock]
  covers: []
  parallel_safe: true
  depends_on: []
  done: true
- id: t2
  title: Add the Postgres task store, schema and test fixtures
  files: [src/taskboard38_api/tasks/db.py, src/taskboard38_api/tasks/store.py, tests/conftest.py, tests/test_task_store.py,
    tests/test_task_db.py, tests/test_task_store_postgres.py, docs/env-vars.md]
  covers: [AC-002.1, AC-002.2, AC-002.3, AC-002.5, AC-002.6]
  parallel_safe: true
  depends_on: [t1]
  done: true
- id: t3
  title: Map title validation errors to contract rule ids
  files: [src/taskboard38_api/tasks/validation.py, tests/test_task_validation.py]
  covers: [AC-002.4]
  parallel_safe: true
  depends_on: []
  done: true
- id: t4
  title: Wire lifespan, DB-aware /ready, 503 and 422 handlers
  files: [src/taskboard38_api/main.py, src/taskboard38_api/tasks/router.py, src/taskboard38_api/tasks/__init__.py, tests/test_health.py]
  covers: [AC-002.1, AC-002.2, AC-002.3, AC-002.4, AC-002.5, AC-002.6]
  parallel_safe: true
  depends_on: [t2, t3]
  done: true
- id: deps
  title: 'Add the missing dependencies: fixture database_url, fixture database_url, fixture database_url, fixture database_url,
    fixture database_url, fixture database_url, fixture database_url, fixture database_url, fixture database_url, fixture
    database_url, fixture database_url, fixture database_url, fixture database_url, fixture postgres, fixture postgres, fixture
    database_url'
  files: [devbox.json, devbox.lock, pyproject.toml, uv.lock]
  covers: []
  parallel_safe: false
  depends_on: []
  added_by: red-check
  done: true
---

# Plan — 002 Keep tasks in Postgres and answer 503 while the database is unreachable

Contract, test seam and data model: [design.md](design.md). The testers write the acceptance tests for AC-002.1 to AC-002.6 first, against the seam in design.md, and retire spec 001's `test_restart_loses_tasks` (AC-001.7, replaced by AC-002.1). Those files are not listed here. Coders do not edit `tests/test_tasks.py` or the acceptance tests of this spec.

## t1 — Add psycopg, psycopg-pool and testcontainers

**Files:** pyproject.toml, uv.lock
**Covers:** none (packages only)
**Goal:** Make the driver, the pool and the test container library importable before any code or test uses them.

**Implementation notes:**
- `dependencies`: `psycopg[binary]>=3.2`, `psycopg-pool>=3.2`.
- `[project.optional-dependencies].dev`: `testcontainers>=4.8` (its `testcontainers.postgres` module; no extra driver).
- Refresh `uv.lock` through devbox (`devbox run -- uv lock`). Never call `uv add` or `pip` directly.
- `devbox run audit` must stay clean. A finding without a fixed version goes in the report and is not suppressed.

**Done when:** `devbox run -- uv run python -c "import psycopg, psycopg_pool, testcontainers.postgres"` succeeds, and `devbox run quality` and `devbox run audit` pass.

## t2 — Add the Postgres task store, schema and test fixtures

**Files:** src/taskboard38_api/tasks/db.py, src/taskboard38_api/tasks/store.py, tests/conftest.py, tests/test_task_store.py, tests/test_task_db.py, tests/test_task_store_postgres.py, docs/env-vars.md
**Covers:** AC-002.1, AC-002.2, AC-002.3, AC-002.5, AC-002.6
**Goal:** Add a durable store behind `get_task_store()` that creates its own schema, survives a process restart, raises `StorageUnavailableError` while the database is unreachable and recovers without a restart. Add the conftest fixtures that the acceptance tests use. All of it exactly as in design.md "Data" and "Test seam".

**Implementation notes:**
- `db.py`: `StorageUnavailableError` (defined here, re-exported by `store.py`), `conninfo()` (`DATABASE_URL` with `postgresql+<driver>://` normalized to `postgresql://`, else `""`), the lazy `get_pool()` with the exact pool settings of design.md, `ensure_schema(conn)` (`SELECT pg_advisory_xact_lock(<constant>)` + the DDL tuple in one transaction, then sets the module flag and logs `task_schema_applied`), `connection(timeout)` context manager (checkout, `ensure_schema` until the flag is set, translates `psycopg.OperationalError`/`InterfaceError` and `psycopg_pool.PoolTimeout` to `StorageUnavailableError` and logs `task_storage_unavailable` with `operation` and the error class name), plus `startup()`, `close()` and `reset()`. Module state is guarded by a `threading.Lock`.
- `store.py`: `TaskRepository` Protocol (`add`, `list_all`, `ping`). `PostgresTaskStore.add` assigns `uuid4()` and `datetime.now(UTC)` and inserts in one transaction. `list_all` uses `SELECT id, title, due_date, created_at FROM tasks ORDER BY created_at, seq`. `ping` uses `connection(timeout=2.0)` with `SELECT 1` and returns `False` on `StorageUnavailableError`. Construction opens nothing.
- Keep the in-memory `TaskStore` (name, `add`, `list_all`, `clear`) and add `ping() -> True`. `get_task_store()` now returns the module's `PostgresTaskStore` instance.
- SQL is constant text with `%s` parameters only (bandit-clean). No f-strings in SQL.
- `tests/conftest.py`: keep `client`. Add the session fixture `postgres` (testcontainers `PostgresContainer("postgres:16-alpine")` with `with_bind_ports(5432, <free port>)`, `.url`, `.stop()`/`.start()` via the wrapped Docker container, `start()` polls `psycopg.connect(url, connect_timeout=1)` until it succeeds). Without Docker it fails with a clear message and never skips. Add the `database_url` fixture as in design.md, and a `contract_send` override that runs the contract cases against `TestClient(app)` with `get_task_store` overridden by a fresh in-memory `TaskStore()`. The contract rules are validation rules and must not need Docker.
- `tests/test_task_store.py`: keep the four tests (they still hold) and add `ping()` on the in-memory store.
- `tests/test_task_db.py` (no database): `conninfo()` with `DATABASE_URL` unset, plain and `postgresql+psycopg://`. The pool kwargs carry `connect_timeout=2` and `statement_timeout=3000`.
- `tests/test_task_store_postgres.py` (uses `database_url`): add/list round trip with equal `id`/`title`/`due_date`/`created_at`, order by `created_at` then `seq`, `ensure_schema` twice is a no-op, `StorageUnavailableError` after `postgres.stop()` within 6 s, recovery after `postgres.start()`.
- `docs/env-vars.md`: a "Database" section with `DATABASE_URL` and the `PG*` fallback.

**Done when:** `devbox run test-fast` passes the unit and integration tests above. Spec 001's tests and the contract accept cases still pass. `devbox run quality` and `devbox run bandit` are clean. The HTTP acceptance tests for 503, `/ready` and `rule` still fail until t4.

## t3 — Map title validation errors to contract rule ids

**Files:** src/taskboard38_api/tasks/validation.py, tests/test_task_validation.py
**Covers:** AC-002.4
**Goal:** Add a pure function that adds the contract's `rule` id to FastAPI validation entries for `title` on `POST /tasks`, per the table in design.md "Contract".

**Implementation notes:**
- `add_rule_ids(errors: Sequence[dict[str, Any]], method: str, path: str) -> list[dict[str, Any]]`: returns new dicts. It sets `rule` only when `method == "POST"`, `path == "/tasks"`, `loc == ["body", "title"]` (list or tuple) and `type` is in the mapping. Everything else passes through unchanged, so entries without a mapping get no `rule` key.
- Constants `TITLE_RULES = {"missing": "title-required", "string_type": "title-required", "string_too_short": "title-min", "string_too_long": "title-max"}`.
- Unit tests: build errors from `TaskCreate.model_validate` failures (missing, `123`, `None`, `""`, `"   "`, 201 chars), prefix `loc` with `"body"` as FastAPI does, and assert the rule. A `due_date` error, a `["body"]` error and another path get no `rule`.

**Done when:** `devbox run test-fast` passes `tests/test_task_validation.py` and `devbox run quality` is clean.

## t4 — Wire lifespan, DB-aware /ready, 503 and 422 handlers

**Files:** src/taskboard38_api/main.py, src/taskboard38_api/tasks/router.py, src/taskboard38_api/tasks/__init__.py, tests/test_health.py
**Covers:** AC-002.1, AC-002.2, AC-002.3, AC-002.4, AC-002.5, AC-002.6
**Goal:** Connect the store and the rule mapping to HTTP, so the app matches the contract in design.md: schema attempt at startup, `503` on outage, `/ready` following the database, and `rule` on title `422`s.

**Implementation notes:**
- `main.py`: a `lifespan` async context manager that calls `db.startup()` (never raises) and `db.close()` on shutdown, passed to `FastAPI(lifespan=...)`.
- `/ready`: `store: Annotated[TaskRepository, Depends(get_task_store)]`. It returns `200 {"status": "ready"}` when `store.ping()` is true, otherwise `JSONResponse(503, {"status": "unavailable"})`. `/health` stays unchanged.
- `@app.exception_handler(StorageUnavailableError)` returns `JSONResponse(status_code=503, content={"detail": "Task storage is unavailable"})`.
- `@app.exception_handler(RequestValidationError)` returns `JSONResponse(status_code=422, content={"detail": add_rule_ids(jsonable_encoder(exc.errors()), request.method, request.url.path)})`, which is FastAPI's default body plus `rule`.
- `router.py`: annotate the dependency as `TaskRepository`. Handlers stay sync and unchanged otherwise.
- `tasks/__init__.py`: re-export `router`, `get_task_store`, `TaskRepository`, `StorageUnavailableError`, `add_rule_ids`.
- `tests/test_health.py`: `/ready` with `get_task_store` overridden by the in-memory `TaskStore()` returns `200 {"status": "ready"}`. With a stub whose `ping()` is false it returns `503 {"status": "unavailable"}`. `/health` is `200` in both cases.

**Done when:** all acceptance tests for AC-002.1 to AC-002.6 pass, the contract check (`tests/test_contract.py`) passes every case, spec 001's remaining tests pass, and `devbox run ci` is green.

## deps — Add the missing dependencies

The red check found these missing; add each to the dependency files only.

- fixture database_url (tests: tests/test_tasks_postgres.py::test_create_with_due_date, tests/test_tasks_postgres.py::test_create_without_due_date, tests/test_tasks_postgres.py::test_empty_database_gets_schema_and_lists_empty, tests/test_tasks_postgres.py::test_invalid_due_date_rejected[2026-02-30], tests/test_tasks_postgres.py::test_invalid_due_date_rejected[2026-12-24T10:00:00], tests/test_tasks_postgres.py::test_invalid_due_date_rejected[24.12.2026], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload0-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload1-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload2-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload3-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload4-title-min], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload5-title-min], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload6-title-max], tests/test_tasks_postgres.py::test_tasks_survive_restart)
- fixture database_url (tests: tests/test_tasks_postgres.py::test_create_with_due_date, tests/test_tasks_postgres.py::test_create_without_due_date, tests/test_tasks_postgres.py::test_empty_database_gets_schema_and_lists_empty, tests/test_tasks_postgres.py::test_invalid_due_date_rejected[2026-02-30], tests/test_tasks_postgres.py::test_invalid_due_date_rejected[2026-12-24T10:00:00], tests/test_tasks_postgres.py::test_invalid_due_date_rejected[24.12.2026], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload0-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload1-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload2-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload3-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload4-title-min], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload5-title-min], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload6-title-max], tests/test_tasks_postgres.py::test_tasks_survive_restart)
- fixture database_url (tests: tests/test_tasks_postgres.py::test_create_with_due_date, tests/test_tasks_postgres.py::test_create_without_due_date, tests/test_tasks_postgres.py::test_empty_database_gets_schema_and_lists_empty, tests/test_tasks_postgres.py::test_invalid_due_date_rejected[2026-02-30], tests/test_tasks_postgres.py::test_invalid_due_date_rejected[2026-12-24T10:00:00], tests/test_tasks_postgres.py::test_invalid_due_date_rejected[24.12.2026], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload0-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload1-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload2-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload3-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload4-title-min], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload5-title-min], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload6-title-max], tests/test_tasks_postgres.py::test_tasks_survive_restart)
- fixture database_url (tests: tests/test_tasks_postgres.py::test_create_with_due_date, tests/test_tasks_postgres.py::test_create_without_due_date, tests/test_tasks_postgres.py::test_empty_database_gets_schema_and_lists_empty, tests/test_tasks_postgres.py::test_invalid_due_date_rejected[2026-02-30], tests/test_tasks_postgres.py::test_invalid_due_date_rejected[2026-12-24T10:00:00], tests/test_tasks_postgres.py::test_invalid_due_date_rejected[24.12.2026], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload0-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload1-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload2-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload3-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload4-title-min], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload5-title-min], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload6-title-max], tests/test_tasks_postgres.py::test_tasks_survive_restart)
- fixture database_url (tests: tests/test_tasks_postgres.py::test_create_with_due_date, tests/test_tasks_postgres.py::test_create_without_due_date, tests/test_tasks_postgres.py::test_empty_database_gets_schema_and_lists_empty, tests/test_tasks_postgres.py::test_invalid_due_date_rejected[2026-02-30], tests/test_tasks_postgres.py::test_invalid_due_date_rejected[2026-12-24T10:00:00], tests/test_tasks_postgres.py::test_invalid_due_date_rejected[24.12.2026], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload0-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload1-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload2-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload3-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload4-title-min], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload5-title-min], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload6-title-max], tests/test_tasks_postgres.py::test_tasks_survive_restart)
- fixture database_url (tests: tests/test_tasks_postgres.py::test_create_with_due_date, tests/test_tasks_postgres.py::test_create_without_due_date, tests/test_tasks_postgres.py::test_empty_database_gets_schema_and_lists_empty, tests/test_tasks_postgres.py::test_invalid_due_date_rejected[2026-02-30], tests/test_tasks_postgres.py::test_invalid_due_date_rejected[2026-12-24T10:00:00], tests/test_tasks_postgres.py::test_invalid_due_date_rejected[24.12.2026], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload0-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload1-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload2-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload3-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload4-title-min], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload5-title-min], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload6-title-max], tests/test_tasks_postgres.py::test_tasks_survive_restart)
- fixture database_url (tests: tests/test_tasks_postgres.py::test_create_with_due_date, tests/test_tasks_postgres.py::test_create_without_due_date, tests/test_tasks_postgres.py::test_empty_database_gets_schema_and_lists_empty, tests/test_tasks_postgres.py::test_invalid_due_date_rejected[2026-02-30], tests/test_tasks_postgres.py::test_invalid_due_date_rejected[2026-12-24T10:00:00], tests/test_tasks_postgres.py::test_invalid_due_date_rejected[24.12.2026], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload0-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload1-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload2-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload3-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload4-title-min], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload5-title-min], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload6-title-max], tests/test_tasks_postgres.py::test_tasks_survive_restart)
- fixture database_url (tests: tests/test_tasks_postgres.py::test_create_with_due_date, tests/test_tasks_postgres.py::test_create_without_due_date, tests/test_tasks_postgres.py::test_empty_database_gets_schema_and_lists_empty, tests/test_tasks_postgres.py::test_invalid_due_date_rejected[2026-02-30], tests/test_tasks_postgres.py::test_invalid_due_date_rejected[2026-12-24T10:00:00], tests/test_tasks_postgres.py::test_invalid_due_date_rejected[24.12.2026], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload0-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload1-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload2-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload3-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload4-title-min], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload5-title-min], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload6-title-max], tests/test_tasks_postgres.py::test_tasks_survive_restart)
- fixture database_url (tests: tests/test_tasks_postgres.py::test_create_with_due_date, tests/test_tasks_postgres.py::test_create_without_due_date, tests/test_tasks_postgres.py::test_empty_database_gets_schema_and_lists_empty, tests/test_tasks_postgres.py::test_invalid_due_date_rejected[2026-02-30], tests/test_tasks_postgres.py::test_invalid_due_date_rejected[2026-12-24T10:00:00], tests/test_tasks_postgres.py::test_invalid_due_date_rejected[24.12.2026], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload0-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload1-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload2-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload3-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload4-title-min], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload5-title-min], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload6-title-max], tests/test_tasks_postgres.py::test_tasks_survive_restart)
- fixture database_url (tests: tests/test_tasks_postgres.py::test_create_with_due_date, tests/test_tasks_postgres.py::test_create_without_due_date, tests/test_tasks_postgres.py::test_empty_database_gets_schema_and_lists_empty, tests/test_tasks_postgres.py::test_invalid_due_date_rejected[2026-02-30], tests/test_tasks_postgres.py::test_invalid_due_date_rejected[2026-12-24T10:00:00], tests/test_tasks_postgres.py::test_invalid_due_date_rejected[24.12.2026], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload0-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload1-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload2-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload3-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload4-title-min], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload5-title-min], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload6-title-max], tests/test_tasks_postgres.py::test_tasks_survive_restart)
- fixture database_url (tests: tests/test_tasks_postgres.py::test_create_with_due_date, tests/test_tasks_postgres.py::test_create_without_due_date, tests/test_tasks_postgres.py::test_empty_database_gets_schema_and_lists_empty, tests/test_tasks_postgres.py::test_invalid_due_date_rejected[2026-02-30], tests/test_tasks_postgres.py::test_invalid_due_date_rejected[2026-12-24T10:00:00], tests/test_tasks_postgres.py::test_invalid_due_date_rejected[24.12.2026], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload0-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload1-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload2-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload3-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload4-title-min], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload5-title-min], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload6-title-max], tests/test_tasks_postgres.py::test_tasks_survive_restart)
- fixture database_url (tests: tests/test_tasks_postgres.py::test_create_with_due_date, tests/test_tasks_postgres.py::test_create_without_due_date, tests/test_tasks_postgres.py::test_empty_database_gets_schema_and_lists_empty, tests/test_tasks_postgres.py::test_invalid_due_date_rejected[2026-02-30], tests/test_tasks_postgres.py::test_invalid_due_date_rejected[2026-12-24T10:00:00], tests/test_tasks_postgres.py::test_invalid_due_date_rejected[24.12.2026], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload0-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload1-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload2-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload3-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload4-title-min], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload5-title-min], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload6-title-max], tests/test_tasks_postgres.py::test_tasks_survive_restart)
- fixture database_url (tests: tests/test_tasks_postgres.py::test_create_with_due_date, tests/test_tasks_postgres.py::test_create_without_due_date, tests/test_tasks_postgres.py::test_empty_database_gets_schema_and_lists_empty, tests/test_tasks_postgres.py::test_invalid_due_date_rejected[2026-02-30], tests/test_tasks_postgres.py::test_invalid_due_date_rejected[2026-12-24T10:00:00], tests/test_tasks_postgres.py::test_invalid_due_date_rejected[24.12.2026], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload0-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload1-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload2-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload3-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload4-title-min], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload5-title-min], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload6-title-max], tests/test_tasks_postgres.py::test_tasks_survive_restart)
- fixture postgres (tests: tests/test_tasks_postgres.py::test_outage_answers_503, tests/test_tasks_postgres.py::test_recovery_without_restart)
- fixture postgres (tests: tests/test_tasks_postgres.py::test_outage_answers_503, tests/test_tasks_postgres.py::test_recovery_without_restart)
- fixture database_url (tests: tests/test_tasks_postgres.py::test_create_with_due_date, tests/test_tasks_postgres.py::test_create_without_due_date, tests/test_tasks_postgres.py::test_empty_database_gets_schema_and_lists_empty, tests/test_tasks_postgres.py::test_invalid_due_date_rejected[2026-02-30], tests/test_tasks_postgres.py::test_invalid_due_date_rejected[2026-12-24T10:00:00], tests/test_tasks_postgres.py::test_invalid_due_date_rejected[24.12.2026], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload0-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload1-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload2-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload3-title-required], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload4-title-min], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload5-title-min], tests/test_tasks_postgres.py::test_invalid_title_rejected[payload6-title-max], tests/test_tasks_postgres.py::test_tasks_survive_restart)
