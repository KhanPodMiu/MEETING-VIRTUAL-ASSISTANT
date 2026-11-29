# ADR-0005: Split Endpoints with FastAPI APIRouter

- **Status:** Accepted

## Context
Putting all REST and WebSocket endpoints directly inside `src/backend/main.py` makes the file bloated, hard to navigate, and a constant source of Git merge conflicts when 6 members work on different meeting stages simultaneously.

## Decision
Split endpoints by domain/meeting stage using FastAPI `APIRouter` under `src/backend/api/` (`pre_meeting`, `during_meeting`, `post_meeting`, `extractions`, `conflicts`, `settings`, `workspaces`) and register them in `main.py` under `/api/v1` (plus `ws_router` for live events). Keep `main.py` focused strictly on app bootstrap, lifespan management, global exception handlers, and static UI mounting.

## Alternatives Considered
- **All routes in `main.py`:** Minimal boilerplate for a tiny prototype, but quickly becomes unmaintainable and blocks parallel PRs.
- **Separate FastAPI sub-applications:** Adds unnecessary mounting and shared-state complexity when all endpoints use the same `AppContext`.

## Consequences
- **(+)** `main.py` remains short and readable (~100 lines).
- **(+)** Clear file ownership per meeting stage reduces merge conflicts and simplifies targeted testing.
- **(-)** Minor boilerplate for shared router helpers (`api/common.py`) and explicit router registration.
