# ADR-0003: Vanilla HTML/CSS/JS Frontend and Python Backend via REST API

- **Status:** Accepted

## Context
We need a lightweight UI (usable both in the browser and wrapped in Electron) connected to an AI/audio processing backend. The team is comfortable with Python and basic web fundamentals, and wants minimal framework boilerplate.

## Decision
- **Frontend:** Vanilla **HTML/CSS/JS** (bundled with Vite, minimal dependencies).
- **Backend:** **Python (FastAPI)** for AI pipelines, audio capture, and business logic.
- **Communication:** **REST API** (`/api/v1/*`) defined in `docs/system_design/api-contract.md` (with a single WebSocket `/ws` channel strictly for live recording events).

## Alternatives Considered
- **React / Next.js:** Adds toolchain complexity and learning curve unnecessary for our UI scope.
- **Python-only UI (Streamlit / Gradio):** Too rigid for custom meeting layouts and Electron packaging.
- **GraphQL / gRPC:** Unnecessary overhead for straightforward CRUD and action endpoints.

## Consequences
- **(+)** Fast onboarding for all members; zero frontend framework lock-in.
- **(+)** Full access to Python's AI, audio, and document-parsing ecosystem.
- **(+)** Clean REST contract decouples frontend and backend development.
- **(-)** Manual DOM state management requires care as UI interactions grow.
