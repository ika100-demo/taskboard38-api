---
spec_id: 001-create-and-list-in-memory-tasks
title: Create and list in-memory tasks
status: done
priority: P1
shape: service-python
---

# 001 — Create and list in-memory tasks

## Problem

The Task API so far only answers health, readiness and metrics; a client cannot record a single task. Users of the taskboard need a place to write down what they have to do and, where it matters, by when. A first, in-memory version lets clients build against the real create and list contract now, before any decision on durable storage.

## Stories

As a taskboard user, I want to create a task with a title and an optional due date, so that I can write down what I have to do and by when.

As a taskboard user, I want to list all my tasks, so that I can see everything I have recorded.

## Acceptance criteria

- **AC-001.1** Given a running service, when a client sends `POST /tasks` with `{"title": "Buy milk", "due_date": "2026-12-24"}`, then the response is `201` with a JSON task holding a server-assigned `id` (a UUID string), `title` `"Buy milk"`, `due_date` `"2026-12-24"` and `created_at` (an ISO 8601 UTC timestamp). (smoke)
- **AC-001.2** Given a running service, when a client sends `POST /tasks` with only `{"title": "Call Anna"}`, then the response is `201` and the returned task has `due_date` `null`.
- **AC-001.3** Given tasks created in the order "A", "B", "C", when a client sends `GET /tasks`, then the response is `200` with a JSON array holding exactly those three tasks, each with `id`, `title`, `due_date` and `created_at` as returned on creation, ordered oldest first. (smoke)
- **AC-001.4** Given a freshly started service with no tasks created, when a client sends `GET /tasks`, then the response is `200` with an empty JSON array `[]`.
- **AC-001.5** Given a running service, when a client sends `POST /tasks` with the title missing, not a string, empty, only whitespace, or longer than 200 characters, then the response is `422` with an error body naming the field `title`, and a following `GET /tasks` does not contain a new task.
- **AC-001.6** Given a running service, when a client sends `POST /tasks` with a `due_date` that is not a valid calendar date in the form `YYYY-MM-DD` (for example `"24.12.2026"`, `"2026-02-30"` or `"2026-12-24T10:00:00"`), then the response is `422` with an error body naming the field `due_date`, and no task is created.
- ~~**AC-001.7**~~ superseded by AC-002.1 on 2026-12-08: Given tasks were created, when the service restarts, then `GET /tasks` returns an empty array, because tasks are kept in memory only.

## Non-goals

- Durable storage of any kind; tasks are lost on restart.
- Reading a single task, updating, completing or deleting tasks.
- Users, authentication or per-user task lists.
- Filtering, sorting options, search and pagination of the list.
- Further task fields (description, priority, status, tags).
- Keeping tasks consistent across several running instances.

## Assumptions

- **A1** The endpoints are `POST /tasks` and `GET /tasks` with JSON bodies (other option: a versioned prefix such as `/api/v1/tasks`; affects AC-001.1–AC-001.7).
- **A2** `id` is a server-assigned UUID string; client-sent `id` or `created_at` values are ignored (other option: sequential integers; affects AC-001.1, AC-001.3).
- **A3** The due date is a calendar date `YYYY-MM-DD` without time or time zone, and dates in the past are accepted (other option: a full timestamp, or rejecting past dates; affects AC-001.1, AC-001.6).
- **A4** The title is trimmed of leading and trailing whitespace before it is stored and must then be 1 to 200 characters long (other option: no trimming, or a different limit; affects AC-001.1, AC-001.5).
- **A5** Invalid input answers `422` with the service's standard validation error body naming the field (other option: `400` with a custom error shape; affects AC-001.5, AC-001.6).
- **A6** The list returns all tasks, oldest first, without pagination (other option: newest first, or a page limit; affects AC-001.3).
- **A7** The service runs as a single instance while tasks are in memory; with several instances each would hold its own tasks (other option: shared storage, which is a later spec; affects AC-001.3, AC-001.7).
- **A8** Duplicate titles are allowed; each `POST` creates a new task (other option: reject duplicates with `409`; affects AC-001.1).

## Notes for the architect

- The smoke test for AC-001.1 creates data and therefore runs only in dev (`writes`); it should use a unique `smoke-<uuid>` title. The read-only smoke check for AC-001.3 should only assert a `200` with a JSON array, since staging and prod hold unknown tasks.

## Open questions

## Changelog

- 2026-12-08 created
- 2026-12-08 priority P1 proposed: P1: normal bug or feature
- 2026-12-08 approved
- 2026-12-08 building
- 2026-12-08 done
- 2026-12-08 AC-001.7 superseded by AC-002.1
