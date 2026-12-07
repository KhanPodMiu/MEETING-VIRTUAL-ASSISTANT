# Conventions

How code is organised and how to extend it. The layers themselves are described in
[architecture.md](architecture.md); the API in [api-contract.md](api-contract.md).

## General

- Code, comments, identifiers and docs are in English. UI text is in English. Prompts, minutes headings and
  starter questions follow the meeting language (`vi` or `en`). The status messages of a live run (from
  `infra/stt` and `services/live_meeting.py`) are still in Vietnamese.
- A comment explains **why**, in one line when possible. The code shows what it does.
- No dead code, no "for later" options. Delete what nothing calls.
- A change to a route, a request/response field or a WebSocket event updates `docs/api-contract.md` in the
  same commit.

## Backend (`src/backend`)

### Imports

- Relative imports inside the package (`from ..domain.meeting import Meeting`).
- `domain/` imports only `core/`. It never imports FastAPI, SQLAlchemy, `httpx` or a provider SDK.
- `ai/` and `services/` depend on the Protocols in `ports.py`, never on a concrete provider class.
- Only `container.py` creates repositories, providers and services. Nothing else calls their constructors.
- Routers get dependencies through `c: ContainerDep` and call **one** service method. A router holds no logic.

### Naming

- Modules and functions in `snake_case`; classes in `PascalCase`; constants in `UPPER_CASE`.
- A service is `<Resource>Service`, a repository `<Aggregate>Repository`, a provider `<Vendor><Kind>`
  (`GroqProvider`, `ElevenLabsRealtimeTranscriber`).
- Request bodies live in `api/schemas.py`; responses reuse the domain models. List responses are wrapped:
  `{ "items": [...] }` (or `segments` / `keys`).
- Ids carry a prefix: `doc_001`, `agd_001` / `agd_m001`, `seg_001`. Meetings and workspaces use UUIDs.

### Errors

- An expected failure raises an `AppError` subclass from `core/errors.py` with a stable `code`
  (`raise NotFoundError("No meeting with id …", code="MEETING_NOT_FOUND")`). The single handler in `main.py`
  turns it into `{ "error": { code, message, details } }`.
- A new code is added to the error table in `docs/api-contract.md`.
- A status check uses `meeting.require({...}, "action")`; a status change uses `meeting.move_to(status)`.
  Do not compare statuses by hand: the allowed moves are the `TRANSITIONS` table in `domain/meeting.py`.
- Infrastructure failures are caught at the edge and turned into an `AppError`, or logged when they must not
  stop the work (an analysis pass during a live meeting).

### Concurrency

- Every `MeetingSession` access goes through `with session:` (an `RLock`).
- **Never call the LLM, the STT provider or the database inside the lock.** Copy what you need, release the
  lock, do the slow call, then lock again, check the status again and apply the result.
- Blocking calls inside the event loop (`LiveSession`) run through `asyncio.to_thread`.

### Style and checks

- `ruff check src/backend` must pass (line length 120; rules E9, F, I, B). CI runs it.
- No test suite: check a change by running the app, or a short script against `create_app()`.

## Desktop app (`src/desktop`)

- Vanilla JS modules, no framework. `dompurify` and `marked` are the only runtime dependencies.
- Each page has one entry (`js/pages/<page>.js` or `js/pages/<page>/index.js`). It loads data and connects the
  page's modules. Shared code goes in `core/` (no DOM layout knowledge) or `components/` (UI pieces).
- Every HTTP call goes through `core/api.js`; it throws `ApiError` with the backend's `code`. Branch on
  `e.code`, never on the message.
- The UI shows what the backend decided. It never sets a meeting status, merges or de-duplicates extractions,
  or fills in a missing value. A missing value is shown as missing ("—", "Not stated").
- Text goes in with `textContent` or `el()` from `core/dom.js`. `innerHTML` is allowed only for constants and for
  Markdown after `DOMPurify.sanitize`.
- State is never shown by colour alone: every badge also has a text label.
- An Enter key during IME composition (Vietnamese Telex/VNI) must not submit.
- CSS: add rules to the file of the component or page in `renderer/styles/`. `styles/main.css` lists the files
  in cascade order; a new file is added there. Use the tokens in `tokens.css` instead of raw values.
- The preload exposes only `window.documeet.backendUrl`. Keep `contextIsolation` and `sandbox` on.

## How to…

### Add an endpoint

1. Add the use case to the right service in `services/` (or a new service, created in `container.py`).
2. Add the request model to `api/schemas.py` if it has a body.
3. Add the route to the router in `api/routers/`. A new router is registered in `main.py`.
4. Add the call to `renderer/js/core/api.js`.
5. Document it in `docs/api-contract.md`.

### Add or change an LLM provider

1. Subclass `ChatCompletionsProvider` in `infra/llm/providers.py` (OpenAI-compatible APIs), or write any class
   with `complete(prompt, *, schema, max_tokens, temperature) -> str` (`LLMClient` in `ports.py`).
2. Put it in the chain in `container.py` (`ResilientLLMClient([...])`). The API key is read from the
   environment at call time, so a key saved in Settings works without a restart. To let users enter a new
   key, add its name to `KEY_NAMES` in `services/settings_service.py` and to `KEY_INFO` in
   `renderer/js/pages/settings.js`.

### Add an LLM task

1. Write the prompt and its JSON schema in `ai/prompts/<task>.py`.
2. Write a class in `ai/` that takes an `LLMClient`, builds the prompt and parses the answer into domain models.
3. Use it from a service; create it in `container.py`.
4. Every item the model claims from the transcript carries `segment_ids` and a `quote`; check it with
   `domain/evidence.py` before keeping it.

### Swap speech-to-text or the archive

Write a class that matches `RealtimeTranscriber` or `ArchiveStorage` in `ports.py` and use it in `container.py`.
A transcriber sends the events `ready`, `level`, `partial`, `committed`, `paused`, `resumed` and `stopping`
through `on_event`, and returns the final transcript text.

### Add a page

1. Add `renderer/<page>.html` with the shell markup (`<aside id="sidebar">`, `<header class="app-header">`)
   and `<script type="module" src="/js/pages/<page>.js">`.
2. Add its name to the page list in `vite.config.mjs`.
3. Import `components/shell.js` for the sidebar and top bar.
