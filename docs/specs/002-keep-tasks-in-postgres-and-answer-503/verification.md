# Verification — 002 Keep tasks in Postgres and answer 503 while the database is unreachable

**Result:** pass
**Commit:** a2bfce0 · **Base:** 8e0520d · **Trace:** 6/6 criteria named by tests (`tests/test_tasks_postgres.py`)

| Criterion | Verdict | Tests | Implementation | Notes |
|---|---|---|---|---|
| AC-002.1 | met | `tests/test_tasks_postgres.py::test_tasks_survive_restart` | `src/taskboard38_api/main.py:37-45` (lifespan, `db.reset` on shutdown), `src/taskboard38_api/tasks/store.py:33,39-53`, `src/taskboard38_api/tasks/db.py:19-28` | Two `TestClient(app)` lifespans on the same `DATABASE_URL`; asserts `200`, the list equals the three create responses exactly (`id`, `title`, `due_date`, `created_at`), titles `A,B,C` and `created_at` ascending. Order `created_at, seq`. |
| AC-002.2 | met | `tests/test_tasks_postgres.py::test_empty_database_gets_schema_and_lists_empty` | `src/taskboard38_api/tasks/db.py:76-87` (`ensure_schema`, advisory lock + idempotent DDL), `db.py:90-110` (`connection` applies schema until flag set; `startup`) | Fixture drops `tasks` first; `200 []` is only reachable once the table exists (an undefined table would raise `ProgrammingError` -> 500). |
| AC-002.3 | met | `tests/test_tasks_postgres.py::test_create_with_due_date`, `::test_create_without_due_date` | `src/taskboard38_api/tasks/store.py:39-48`, `src/taskboard38_api/tasks/models.py:33-40,51-53` | Asserts `201`, exactly the four fields, lowercase UUID regex, trimmed `"Buy milk"`, `due_date` `"2026-12-24"` / `null`, `created_at` matching `YYYY-MM-DDTHH:MM:SS.ffffffZ`. |
| AC-002.4 | met | `tests/test_tasks_postgres.py::test_invalid_title_rejected` (7 cases), `::test_invalid_due_date_rejected` (3 cases) | `src/taskboard38_api/main.py:78-82`, `src/taskboard38_api/tasks/validation.py:8-29`, `src/taskboard38_api/tasks/models.py:21-40` | Missing, `123`, list, `null`, `""`, whitespace, 201 chars, and the three bad dates: `422`, entry with `loc` `["body","title"\|"due_date"]`, non-empty `msg`, title `rule` per contract, following `GET /tasks` is `[]`. |
| AC-002.5 | met | `tests/test_tasks_postgres.py::test_outage_answers_503` | `src/taskboard38_api/main.py:72-75` (503 handler), `main.py:64-69` (`/ready` via `ping`), `src/taskboard38_api/tasks/db.py:30-33,56-73,90-101` (2 s connect, 3 s statement, 3 s checkout; error translation), `store.py:55-61` | After `postgres.stop()`: `GET` and `POST /tasks` each `503` with exact body in < 6 s, `/ready` `503`, `/health` `200`; after restart the outage task is absent. |
| AC-002.6 | met | `tests/test_tasks_postgres.py::test_recovery_without_restart` | `src/taskboard38_api/tasks/db.py:61-71` (`check=ConnectionPool.check_connection`, `reconnect_timeout=5.0`), `store.py:55-61` | Same client, no lifespan restart: after `postgres.start()` `/ready` reaches `200` (polled up to 10 s as design.md allows), `GET` `200` with prior data, `POST` `201`, `/ready` `200`. |

## Non-goals

The spec lists no non-goals. No code beyond the spec (no web UI, auth or pagination) was added; no template-owned files (`Dockerfile`, `ci.yml`, `devbox.json`) changed. ✔

## Deviations from the plan

- `.secrets.baseline.json` changed outside every task's `files` (t4 commit: baseline refresh for the placeholder URLs and the test container password); acceptable.
- `tests/test_tasks_postgres.py` and `tests/test_tasks.py` (retired `test_restart_loses_tasks`, AC-001.7 superseded by AC-002.1 in spec 001) are outside task `files`; the plan excludes acceptance tests from tasks explicitly; acceptable.
- `docs/adr/*`, `docs/backlog.md`, spec 001 `spec.md`, the contract copy and this spec's `spec/plan/design.md` are planning-phase artefacts; acceptable.
- `tests/conftest.py` was written by the testers (`be1ed4e`, `9ecad4e`) though design.md says t2 writes it and testers do not edit it; t2 then added `contract_send`. Matches the test seam; acceptable.
- `main.py:45` lifespan shutdown calls `db.reset()` instead of the planned `db.close()`; reset also closes the pool and clears the schema flag, which makes the in-process restart of AC-002.1 behave like a fresh process. `db.close()` is now unused. Acceptable.
- Task `deps` lists `fixture database_url` 14 times and `fixture postgres` twice as missing "dependencies" with files `devbox.json`, `devbox.lock`; the red check took test fixtures for packages. The task was closed as a no-op (`ed5c2b8`), no files changed. Acceptable for the build; the generated task itself is a platform defect.
- Empty commit `1764fd1` with message `x`; no content. Acceptable, but drop or squash it before merge.
- All tasks `done: true`.

## Contract

Matches `design.md` and the system contract: `503 {"detail": "Task storage is unavailable"}` on both endpoints, `/ready` `200 {"status": "ready"}` / `503 {"status": "unavailable"}`, `/health` unchanged, `rule` ids `title-required|title-min|title-max` on title `422` entries only (`validation.py:8-13`). Contract check (`tests/test_contract.py`) green in `devbox run ci`. ✔

## Mutation check (report only)

6 of 20 mutants tested in 90 s (time budget of 90 s, `--budget`); the score covers the tested ones.

4 of 6 mutants of the changed code were caught by the acceptance tests (67 %; spec 152, report only).

Survived (a test that names the criterion would fail if it checked this):
- `src/taskboard38_api/tasks/db.py:42 False → True`
- `src/taskboard38_api/tasks/db.py:31 2 → 3`
