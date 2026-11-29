# ADR-0001: Adopt Modular Monolith Architecture

- **Status:** Accepted

## Context
Our 6-member student team needs to ship an end-to-end Meeting Intelligence Assistant within a tight semester timeline. Members have varying backend experience, and we need clear code ownership without operational complexity.

## Decision
Structure the backend as a **modular monolith** under `src/backend/`, organized into isolated domain packages running inside a single process.

## Alternatives Considered
- **Microservices:** Overkill for our scale; adds networking, deployment, and debugging overhead beyond the team's bandwidth. Also, **SKILL ISSUE**
- **Flat scripts / unstructured monolith:** Fast initially, but causes merge conflicts when 6 members work in parallel.

## Consequences
- **(+)** Simple local setup, debugging, and single-container deployment (`uvicorn` / Docker).
- **(+)** Clear module boundaries let team members develop and unit-test features independently.
- **(-)** Modules cannot be scaled independently (acceptable for single-user/small-team usage).
- **(-)** Requires discipline in code reviews to prevent tight cross-module coupling.
