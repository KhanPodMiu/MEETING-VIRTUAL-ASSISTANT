# 0001. Layered backend with a composition root

- Status: accepted
- Date: 2026-12-08

## Context

The course version of the backend kept the business rules in the FastAPI routers. The live meeting router was
476 lines and mixed the WebSocket, the speech-to-text session, the LLM calls and the status checks. A meeting's
state was an untyped dictionary, and status checks were repeated `if` statements spread over many files. Each
provider was called directly wherever it was needed, so changing one meant editing several places.

## Decision

Split the backend into layers: `api` → `services` → `domain` / `ai` → `ports` ← `infra`.

- `domain/` holds typed entities and the rules (status transitions, agenda state machine, extraction merge,
  evidence checks) with no framework imports.
- `ports.py` defines the provider interfaces as Protocols; `infra/` implements them.
- `services/` hold the use cases; routers only parse the request and call one service method.
- `container.py` is the only place that builds objects (manual dependency injection, no library).
- Every expected failure is an `AppError` with a stable code, turned into one error envelope by one handler.

## Consequences

- A provider (LLM, speech-to-text, archive) is swapped by writing one class and changing `container.py`.
- Status rules live in one table (`TRANSITIONS`), so an invalid move fails the same way everywhere.
- More files and one level of indirection. Small changes now touch a router, a service and sometimes a domain
  module.
- The repositories are concrete classes over JSON files, not behind a port: there is a single storage layer.
  Moving to a database means rewriting `infra/storage/repositories.py` with the same methods.
