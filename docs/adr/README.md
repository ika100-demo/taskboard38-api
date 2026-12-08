# Architecture decision records

| ADR | Decision |
|---|---|
| [001](001-postgres-task-storage.md) | Tasks are stored in Postgres through psycopg 3 and psycopg-pool with plain SQL; the API owns its schema as idempotent DDL applied at startup and on first use |
