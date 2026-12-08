---
spec_id: 002-keep-tasks-in-postgres-and-answer-503
title: Keep tasks in Postgres and answer 503 while the database is unreachable
status: done
priority: P1
shape: service-python
parent: ika100-demo/taskboard38-gitops:001-persistent-tasks-in-postgres-viewed-and
---

# 002 — Keep tasks in Postgres and answer 503 while the database is unreachable

## Problem

The Task API keeps tasks in memory only, so every restart or redeploy of the API loses every task that was recorded. And the only way to record or see a task is to call the API directly: the taskboard's website has no task features yet and is not connected to the API. Taskboard users therefore cannot rely on the taskboard at all. Now that create and list work in the API, keeping the tasks durably and putting them in front of people in the browser makes the taskboard usable for the first time.

## System context

Slice of the system plan `001-persistent-tasks-in-postgres-viewed-and` in `ika100-demo/taskboard38-gitops` for `taskboard38-api` (service-python). The system criteria and the contract below are binding: every criterion of this spec implements one of them and names it: `(system AC-<NNN>.<n>)`.

### System criteria

- **AC-001.1** Given tasks "A", "B" and "C" were created through the Task API, when the API is restarted or redeployed, then `GET /tasks` returns `200` with exactly those three tasks, each with the same `id`, `title`, `due_date` and `created_at` as returned on creation, ordered oldest first.
- **AC-001.2** Given the tasks are kept in the database, when a client sends `POST /tasks` with a valid body or `GET /tasks`, then the responses keep the existing create and list contract of the Task API: `201` with `id`, `title`, `due_date`, `created_at` on create, `422` naming the field `title` or `due_date` for invalid input, and a rejected create adds no task. (guard)
- **AC-001.8** Given the database cannot be reached, when a client sends `GET /tasks` or `POST /tasks`, then the API answers `503` with an error body and `/ready` reports not ready; and when the database is reachable again, then the API serves both requests again without being restarted.

### Contract

Provider: `taskboard38-api`. Consumer: `taskboard38-web`, server-side only, at `TASK_API_URL` (`http://taskboard38-api` in the cluster). Content type `application/json`. No authentication (spec non-goal). Base path: none. This is the existing contract of spec 001-create-and-list-in-memory-tasks of the API, unchanged except for the `rule` key on title errors and the new `503` answers.

### Task (response object)

| Field | Type | Meaning |
|---|---|---|
| `id` | string | server-assigned UUID4, lowercase hyphenated |
| `title` | string | the trimmed title, 1 to 200 characters |
| `due_date` | string `YYYY-MM-DD` or `null` | calendar date without time; past dates allowed |
| `created_at` | string | ISO 8601 UTC, `YYYY-MM-DDTHH:MM:SS.ffffffZ`; unchanged across restarts |

### `GET /tasks`

- `200`: JSON array of Task, all tasks, oldest first by `created_at`, no pagination; `[]` when there are none.
- `503`: `{"detail": "Task storage is unavailable"}` when the database cannot be reached.

### `POST /tasks`

Request body:

| Field | Type | Rules |
|---|---|---|
| `title` | string, required | JSON string only; trimmed of leading and trailing whitespace; 1 to 200 characters after trimming |
| `due_date` | string or `null`, optional (default `null`) | exactly `YYYY-MM-DD` and a real calendar date |

Other fields (`id`, `created_at`, anything else) are ignored.

- `201`: the created Task.
- `422`: validation error (see Errors); nothing is stored.
- `503`: `{"detail": "Task storage is unavailable"}` when the database cannot be reached; nothing is stored.

### Probes

- `GET /health`: `200` whenever the process runs, also while the database is down.
- `GET /ready`: `200` `{"status": "ready"}` when the database answers; `503` while it cannot be reached; back to `200` without restart once it answers again.

### Rules

```yaml
rules:
  - id: title-required
    endpoint: POST /tasks
    field: title
    kind: required
    value: true
    provider: taskboard38-api
    consumers: [taskboard38-web]
  - id: title-min
    endpoint: POST /tasks
    field: title
    kind: min_length
    value: 1
    provider: taskboard38-api
    consumers: [taskboard38-web]
  - id: title-max
    endpoint: POST /tasks
    field: title
    kind: max_length
    value: 200
    provider: taskboard38-api
    consumers: [taskboard38-web]
```

Lengths count the title after trimming leading and trailing whitespace, so a title of only whitespace breaks `title-min`. `due_date` must be `null`, absent, or a real calendar date `YYYY-MM-DD` (`"24.12.2026"`, `"2026-02-30"` and `"2026-12-24T10:00:00"` are rejected with `loc` `["body", "due_date"]`); the web UI's date picker only produces valid dates, so it does not check the format itself, and shows the API's `msg` at the due date field if a `422` names it.

### Errors

```yaml
errors:
  status: 422
  body:
    list: detail
    field: loc
    rule: rule
    message: msg
  unlisted:
    message: "The task could not be saved. Please try again."
```

A `422` body is FastAPI's validation body: `{"detail": [{"loc": ["body", "title"], "msg": "...", "type": "...", "rule": "title-max"}]}`. `loc` is a path whose last element is the field (`title` or `due_date`); a consumer also accepts a plain field name there. `rule` is set to the rule id of the Rules above for title errors (missing or not a string: `title-required`; empty or whitespace: `title-min`; over 200: `title-max`) and absent otherwise. The web UI shows the entry's `msg` at the field its `loc` names and keeps the entered values; an entry naming no known field is shown as the form message "The task could not be saved. Please try again.".

A response the contract does not list (any other status, a `503`, a body that is not JSON, a network error or a timeout) is treated alike: on `POST /tasks` the form shows "The task could not be saved. Please try again." and keeps the entered values; on `GET /tasks` the start page shows "Tasks could not be loaded. Please try again later." in place of the list. The `503` body's `detail` is for logs only.

### Timeouts

- Web UI to API, `GET /tasks` (server-side, while rendering the start page): 3 seconds. On timeout or connection error the page renders with status `200` and "Tasks could not be loaded. Please try again later."; no retry within the request.
- Web UI to API, `POST /tasks`: 5 seconds. On timeout or connection error the form shows "The task could not be saved. Please try again." and keeps the entered values; never retried automatically, because a retried create could store the task twice.
- API to Postgres: connect timeout 2 seconds, statement timeout 3 seconds, so the API answers `503` within 6 seconds at worst while the database is down or slow. The connection pool re-validates connections, so the API recovers without restart once the database answers again; `/ready` checks the database with the same 2 second connect timeout.
- When the API is down altogether (pod not ready), the Service has no endpoint and the web UI sees a connection error, handled as above.

### Contract rules

Copy: `contract/001-persistent-tasks-in-postgres-viewed-and.json`, from plan `001-persistent-tasks-in-postgres-viewed-and` at `ika100-demo/taskboard38-gitops@9dfc6c7`. The repo's contract check reads it.

| Rule | Endpoint | Field | Kind | Value | Status | Role |
|---|---|---|---|---|---|---|
| title-max | POST /tasks | title | max_length | 200 | 422 | provider |
| title-min | POST /tasks | title | min_length | 1 | 422 | provider |
| title-required | POST /tasks | title | required | True | 422 | provider |

Errors: status 422; body `detail[]` of objects with `loc`, `rule`, `msg`; responses the contract does not list: show "The task could not be saved. Please try again.".

### Provided by the system

The gitops part of this plan wires these for this repo; rely on them, do not ask for them again:

- resource `postgres`: env `DATABASE_URL`, `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`

### Notes for this repo

Connection settings come from the `uses: postgres` wiring (DATABASE_URL and the PG* variables); never hard-code them.
The API owns its schema (created or migrated at startup, idempotent); the database starts empty (spec A2).
Startup must not fail when the database is down; /health stays 200 so Kubernetes does not restart-loop the pod.
The shared title rules add a `rule` key to the 422 `detail` entries; `loc`, `msg` and `type` stay as they are.

## Stories

<!-- As a <persona>, I want <goal>, so that <benefit>. -->

## Acceptance criteria

- **AC-002.1** Given tasks "A", "B" and "C" were created with `POST /tasks` against the database named by `DATABASE_URL`, when the API process is restarted with the same `DATABASE_URL`, then `GET /tasks` returns `200` with exactly those three tasks, each with the same `id`, `title`, `due_date` and `created_at` as returned on creation, ordered oldest first by `created_at` (system AC-001.1) (replaces AC-001.7)
- **AC-002.2** Given an empty database without the API's tables, when the API starts and a client sends `GET /tasks`, then the API has created its schema itself and the response is `200` with `[]` (system AC-001.1)
- **AC-002.3** Given the tasks are kept in the database, when a client sends `POST /tasks` with `{"title": "Buy milk", "due_date": "2026-12-24"}` or with only `{"title": "Call Anna"}`, then the response is `201` with `id` (a UUID string), the trimmed `title`, `due_date` `"2026-12-24"` or `null`, and `created_at` in the form `YYYY-MM-DDTHH:MM:SS.ffffffZ`, exactly as before the switch to the database (system AC-001.2)
- **AC-002.4** Given the tasks are kept in the database, when a client sends `POST /tasks` with the title missing, not a string, empty, only whitespace or longer than 200 characters, or a `due_date` that is not a real calendar date `YYYY-MM-DD`, then the response is `422` whose `detail` list has an entry with `loc` `["body", "title"]` or `["body", "due_date"]` and a non-empty `msg`, a title entry also carries `rule` `title-required`, `title-min` or `title-max` as in the contract, and a following `GET /tasks` holds no new task (system AC-001.2)
- **AC-002.5** Given the database cannot be reached, when a client sends `GET /tasks` or `POST /tasks`, then the API answers `503` with `{"detail": "Task storage is unavailable"}` within 6 seconds, stores nothing, `GET /ready` answers `503` and `GET /health` still answers `200` (system AC-001.8)
- **AC-002.6** Given the database was unreachable and is reachable again, when a client sends `GET /tasks` and `POST /tasks` without the API being restarted, then both are answered as by a healthy service (`200` and `201`) and `GET /ready` answers `200` (system AC-001.8)

## Non-goals

## Assumptions

<!-- Spec 149: decisions taken by default, approved with the spec. One bullet each: - **A1** <the decision> (other option: <…>; affects AC-…). A revised one is struck through (~~…~~), never deleted. -->

## Open questions

<!-- Only what may not be decided by default (spec 149): security or access, money, destroying or migrating data, or a request too ambiguous to build. Approval is refused while any is open. Strike answered ones (~~…~~) and fold the answer into the criteria. -->

<!-- Priority levels (spec 196) for the product-manager's PRIORITY line: P0 an outage, data loss, a security problem, or something that blocks all other work; P1 a normal bug or feature; the fallback when nothing signals urgency; P2 cosmetic, a convenience, or something with an easy workaround. A reason is "P<n>: <phrase>", one of: P0: outage, data loss, security problem, blocks all other work; P1: normal bug or feature; P2: cosmetic, convenience, easy workaround. -->

## Changelog

- 2026-12-08 created from the system plan, with its criteria (spec 147)
- 2026-12-08 approved
- 2026-12-08 building
- 2026-12-08 done
