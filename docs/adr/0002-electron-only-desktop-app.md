# 0002. Electron is the only client

- Status: accepted
- Date: 2026-12-08

## Context

The course version had two ways to use the app: a web UI served by the backend at `http://127.0.0.1:8000`, and an
Electron window that loaded that same URL. The backend therefore served static files, both clients had to be kept
working, and the UI could run in a browser that had no access to the local microphone setup the backend expects.

## Decision

Ship only the Electron app.

- The backend serves the API only. It no longer serves the UI.
- Electron starts the backend on a free port and serves the built renderer at the custom origin
  `app://documeet`, registered as a secure, standard scheme. The backend allows that origin through CORS.
- The preload script gives the renderer only the backend URL. The renderer stays sandboxed with context
  isolation.
- `npm run dev` runs the Vite dev server inside the Electron main process for hot reload. It is a development
  tool, not a web version.
- `MIA_BACKEND_URL` lets Electron use a backend that is already running, for example the Docker container.

## Consequences

- One client to build and test. The renderer and the backend can change their contract freely together.
- The UI has a real origin, so absolute links (`/during.html`) and `fetch` work as on the web.
- Running the UI in a plain browser is no longer supported.
- The renderer and backend are separate processes, so cross-origin rules apply to every request.
