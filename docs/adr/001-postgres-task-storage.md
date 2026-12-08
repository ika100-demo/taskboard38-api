# ADR-001: Postgres task storage

**Status:** Proposed (2026-12-08)

## Context

Spec 002 moves tasks from the in-memory store to Postgres, which the system plan provides (`DATABASE_URL` or `PG*`). The API must create its own schema, survive a missing database at startup, and answer `503` while storage is down.

## Decision

Tasks are stored in Postgres through psycopg 3 and psycopg-pool with plain SQL; the API owns its schema as idempotent DDL applied at startup and on first use

## Consequences

- The schema is idempotent DDL in `tasks/db.py`, run under an advisory lock so replicas do not race; later table changes append statements. Alembic comes only when a change cannot be idempotent.
- Startup never fails on the database; the schema is applied on first use, so a late database needs no restart.
- Storage outages become one `StorageUnavailableError`, answered as `503`; other database errors stay `500`.
- Tests that touch the database need Docker (testcontainers), locally and in CI.
- See `docs/specs/002-keep-tasks-in-postgres-and-answer-503/design.md` for the timeouts and the test seam.
