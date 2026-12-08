# Verification — 001 Create and list in-memory tasks

**Result:** pass
**Commit:** aad8782 · **Base:** 720fc98 · **Trace:** 7/7 criteria named by tests

| Criterion | Verdict | Tests | Implementation | Notes |
|---|---|---|---|---|
| AC-001.1 | met | `tests/test_tasks.py::test_create_task_with_due_date`, `tests/test_smoke_tasks.py::test_smoke_create_task` | `src/taskboard38_api/tasks/router.py:17`, `src/taskboard38_api/tasks/store.py:19`, `src/taskboard38_api/tasks/models.py:51` | asserts 201, exact field set, UUID4 regex for `id`, `title` "Buy milk", `due_date` "2026-12-24", `created_at` ISO 8601 with `Z`; smoke test is `smoke` + `writes` with a `smoke-<uuid>` title |
| AC-001.2 | met | `tests/test_tasks.py::test_create_task_without_due_date` | `src/taskboard38_api/tasks/models.py:40` | asserts 201 and `due_date` is `null` |
| AC-001.3 | met | `tests/test_tasks.py::test_list_tasks_in_creation_order`, `tests/test_smoke_tasks.py::test_smoke_list_tasks` | `src/taskboard38_api/tasks/router.py:28`, `src/taskboard38_api/tasks/store.py:30` | asserts 200 and the list equals the three creation responses in order A, B, C (exactly three, same values); the smoke test only checks 200 and an array, as the architect note asks |
| AC-001.4 | met | `tests/test_tasks.py::test_list_tasks_empty` | `src/taskboard38_api/tasks/router.py:29`, `src/taskboard38_api/tasks/store.py:15` | fresh `TaskStore` via the design's test seam; asserts 200 and `[]` |
| AC-001.5 | met | `tests/test_tasks.py::test_invalid_title_rejected`, `tests/test_tasks.py::test_title_of_200_chars_accepted` | `src/taskboard38_api/tasks/models.py:36` | covers missing, 123, list, null, "", "   ", 201 chars; asserts 422, `loc` `["body","title"]`, following `GET /tasks` is `[]`; 200 chars accepted as the boundary |
| AC-001.6 | met | `tests/test_tasks.py::test_invalid_due_date_rejected` | `src/taskboard38_api/tasks/models.py:21` | all three spec examples; asserts 422, `loc` `["body","due_date"]`, no task created |
| AC-001.7 | met | `tests/test_tasks.py::test_restart_loses_tasks` | `src/taskboard38_api/tasks/store.py:39` | restart simulated by replacing the store through the design's seam (design.md "Test seam"); the store is a process-local list with no I/O, so a real restart starts empty |

## Non-goals

No durable storage, no single-task read/update/delete routes, no auth or per-user lists, no filtering/sorting/pagination, no extra task fields. Only `POST /tasks` and `GET /tasks` were added; no template-owned layout changed. ✔

## Deviations from the plan

- `tests/test_tasks.py` and `tests/test_smoke_tasks.py` are in no task's `files`; acceptable, the plan states the acceptance tests are written by the testers before t1.
- `docs/specs/001-.../spec.md` (status `building`), `design.md`, `plan.md` changed; acceptable, spec workflow documents.
- All tasks (t1, t2) have `done: true`.

## Contract

No `contract/` copy exists (service is not a shared-rules provider). The build matches the contract in `design.md`: paths without prefix, `TaskCreate` strict string title trimmed 1..200, `due_date` regex plus `date.fromisoformat`, unknown fields ignored, FastAPI default 422 body with `loc`, `created_at` serialized `YYYY-MM-DDTHH:MM:SS.ffffffZ`, `task_created` log with `task_id` only. ✔

## Mutation check (report only)

13 of 15 mutants of the changed code were caught by the acceptance tests (87 %; spec 152, report only).

Survived (a test that names the criterion would fail if it checked this):
- `src/taskboard38_api/tasks/models.py:25 or → and`
- `src/taskboard38_api/tasks/store.py:43 return value → None`
