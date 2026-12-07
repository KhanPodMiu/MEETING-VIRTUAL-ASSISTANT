# Architecture

DocuMeet is a desktop app made of two processes. Electron shows the UI. A local Python backend (FastAPI) holds
the data and talks to the speech-to-text and LLM providers.

```mermaid
flowchart LR
    subgraph Electron["Electron (src/desktop)"]
        Main["main process<br/>starts the backend, serves app://documeet"]
        Renderer["renderer<br/>vanilla JS pages"]
    end
    subgraph Backend["Python backend (src/backend)"]
        API["FastAPI<br/>REST + WebSocket"]
    end
    Mic(("Microphone"))
    Main -- spawns uvicorn --> API
    Renderer -- "HTTP /api/v1" --> API
    Renderer -- "WS /ws/meetings/{id}/live" --> API
    Mic --> API
    API -- "WebSocket audio" --> ElevenLabs["ElevenLabs<br/>realtime STT"]
    API -- HTTPS --> Groq["Groq<br/>(OpenRouter as fallback)"]
    API --> Data[("data/<br/>JSON files, recordings, archive")]
```

The backend records the microphone itself (`sounddevice`), so the renderer never handles audio. The contract
between the two processes is in [api-contract.md](api-contract.md).

## Desktop app (`src/desktop`)

| Path | Role |
|---|---|
| `main/index.js` | App lifecycle: single instance, picks the backend (spawned, or `MIA_BACKEND_URL`), shows `loading.html` then the home page or `error.html` |
| `main/backend-process.js` | `BackendProcess`: finds the venv Python, starts `uvicorn src.backend.main:app` on a free port, waits for `/api/v1/health`, stops it on quit |
| `main/protocol.js` | Serves `renderer/dist` at `app://documeet/`, so pages have a real origin for CORS and absolute links work |
| `main/window.js` | The window: blocks navigation outside the app, macOS title bar |
| `main/preload.js` | Gives the renderer `window.documeet.backendUrl` and nothing else; the renderer stays sandboxed |
| `renderer/` | Vite multi-page app: `index.html` (home), `during.html` (live), `after_meeting.html` (review), `settings.html` |

`npm run dev` starts the Vite dev server inside the Electron main process and loads the pages from it, with hot reload.

Renderer code:

```
renderer/js/
  core/          api.js (REST client, ApiError), live-socket.js, dom.js, format.js
  components/    shell (sidebar + top bar), library (minutes and workspaces), workspace-dialog,
                 review-list (conflicts and flagged items), icons
  pages/home/    index, files (upload), agenda-editor, points
  pages/live/    index, state, recorder (socket), transcript, agenda, captured, ask, tabs
  pages/         review.js, settings.js
renderer/styles/ main.css imports everything else in cascade order: tokens, base, layout,
                 components/*, pages/*
```

Each page's `index.js` loads data and connects its modules. The modules only draw what the backend sent; the UI
never decides a status, merges extractions or guesses a missing value.

## Backend (`src/backend`)

Layered, with a single composition root:

```mermaid
flowchart TB
    api["api/<br/>routers, request schemas"] --> services["services/<br/>use cases"]
    services --> domain["domain/<br/>entities and rules"]
    services --> ai["ai/<br/>LLM tasks + prompts"]
    ai --> ports["ports.py<br/>interfaces"]
    services --> ports
    infra["infra/<br/>storage, llm, stt, documents"] -. implements .-> ports
    container["container.py"] -. wires .-> api & services & infra
```

| Layer | Contents | May import |
|---|---|---|
| `core/` | `Config` (env), `AppError` hierarchy, `clock.now()` | nothing from the app |
| `domain/` | Pydantic entities and pure rules: `Meeting` + status transitions, agenda proposal and state machine, evidence checks, `ExtractionLedger` (merge, conflicts), minutes rendering, `MeetingSession` | `core` |
| `ports.py` | Protocols: `LLMClient`, `RealtimeTranscriber`, `DocumentConverter`, `ArchiveStorage` | nothing from the app |
| `ai/` | One class per LLM task (`AgendaGenerator`, `AgendaTracker`, `ItemExtractor`, `MinutesWriter`, `MeetingAssistant`); prompts and JSON schemas in `ai/prompts/` | `core`, `domain`, `ports` |
| `infra/` | `storage/` (JSON file repositories, local archive), `llm/` (Groq, OpenRouter, `ResilientLLMClient`), `stt/` (ElevenLabs realtime), `documents/` (MarkItDown) | `core`, `domain`, `ports` |
| `services/` | Use cases, one service per resource, plus `SessionRegistry` and `LiveMeetingService` | `core`, `domain`, `ai`, `ports`; from `infra/` only the repositories and the `ConversionError` / `ArchiveError` types |
| `api/` | FastAPI routers: parse the request, call one service method, return its result | `services`, `domain`, `container`, response models from `ai` |
| `container.py` | Builds every repository, adapter and service once | everything |
| `main.py` | `create_app()`: middleware, error handlers, routers | `api`, `container` |

### Design patterns

| Pattern | Where | Why |
|---|---|---|
| Composition root / dependency injection | `container.py`, `api/deps.py` | One place decides which implementation is used; a router gets the container through `Depends` |
| Repository | `infra/storage/repositories.py` | Services never read or write files themselves. The repositories are concrete classes, not a port: there is one storage layer |
| Strategy / Adapter (ports) | `ports.py` + `infra/*` | A new LLM, STT or storage provider is one class with the same methods |
| Template Method | `infra/llm/providers.py` | `ChatCompletionsProvider.request` does the HTTP call; Groq and OpenRouter only add their payload fields |
| Chain of responsibility | `ResilientLLMClient` | Tries Groq twice, then OpenRouter; checks every answer against the JSON schema before accepting it |
| State | `MeetingStatus` + `TRANSITIONS` in `domain/meeting.py`, `AgendaStateMachine` | Every allowed status change is in one table; anything else raises `InvalidStateError` |
| Identity map | `SessionRegistry` | One in-memory `MeetingSession` per meeting, loaded from its files once, guarded by its lock |
| Observer | `LiveSession` emit callback | The live run publishes events; the WebSocket router only forwards them |

### State and storage

There is no database: everything is a file under `MIA_DATA_DIR` (default `data/`), laid out in
[Data files](#data-files).

- **Meeting records** `data/meetings/<meeting_id>/*.json`: the meeting, its documents, agenda, transcript and
  minutes. Each file is rewritten whole through a temporary file and a rename, so a crash never leaves half a file.
- **Working files** `data/meetings/<meeting_id>/during_meeting/` and `post_meeting/`: the recording, the
  transcript text files and the minutes Markdown.
- **Archive** `data/archive/<meeting_id>/`: confirming the minutes copies the meeting folder here, then deletes
  its working files; the JSON records stay. Another `ArchiveStorage` (for example Supabase Storage) can replace
  `LocalArchiveStorage` in `container.py`.
- **Workspaces** `data/workspaces.json`.
- **Settings** `data/settings.json`: API keys typed in the app.
- **In memory only**: extractions and conflicts (`ExtractionLedger`), Q&A history. After a restart, reading the
  extractions of a finished meeting runs the extractor again over its transcript.

A `MeetingSession` has a re-entrant lock. Services copy what they need under the lock, call the LLM or STT
**outside** it, then take the lock again to apply the result and re-check the status.

### Live pipeline

```mermaid
sequenceDiagram
    participant UI as Live page
    participant WS as api/routers/live.py
    participant L as LiveSession
    participant STT as ElevenLabs transcriber
    participant AI as AgendaTracker / ItemExtractor
    UI->>WS: open /ws/meetings/{id}/live
    WS->>L: LiveMeetingService.open (meeting must be ready)
    L->>STT: stream(on_event, stop, pause)
    STT-->>L: ready, level, partial, committed
    L-->>UI: envelope {type, seq, data}
    Note over L: every 3rd committed sentence
    L->>AI: track agenda, then extract (in a thread)
    AI-->>L: proposals
    L-->>UI: agenda.item_state, extraction.*, conflict.created
    UI->>WS: {"type": "stop"}
    STT-->>L: final transcript
    L-->>UI: done (meeting is processing)
```

Only one meeting records at a time (`LiveMeetingService.microphone` lock). If the socket closes or the run fails
before `done`, the meeting is put back to `ready`, even when the run is cancelled. If the whole backend stops
during a run, `SessionRegistry` moves the meeting to `processing` or `ready` when it is next loaded.

### Meeting lifecycle

```mermaid
stateDiagram-v2
    [*] --> draft: POST /meetings
    draft --> ready: PUT agenda
    ready --> draft: POST agenda/generate
    ready --> live: WS ready
    live --> paused: pause
    paused --> live: resume
    live --> ready: run abandoned
    paused --> ready: run abandoned
    live --> processing: done
    paused --> processing: done
    processing --> review: POST minutes/generate
    review --> archived: POST minutes/confirm
    archived --> [*]
```

## Data files

```
data/
  settings.json                 API keys typed in the app
  workspaces.json               [Workspace]
  meetings/<meeting_id>/
    meeting.json                Meeting
    documents.json              [StoredDocument]: Document + the converted text and headings
    agenda.json                 [AgendaItem]
    transcript.json             { segments: [Segment], full_text, updated_at }
    minutes.json                Minutes, with its action_items
    during_meeting/audio/record.wav
    during_meeting/transcript/transcript.txt, transcript_live.tsv
    post_meeting/meeting_minutes/minutes_draft.md, minutes_final.md
  archive/<meeting_id>/         copy of the meeting folder at confirmation
```

The JSON shapes are the domain models of the same name (see [api-contract.md](api-contract.md#schemas)).
A meeting points to others by id: `previous_meeting_id` (the meeting it follows up) and `workspace_id`.
Deleting a workspace clears `workspace_id` in every `meeting.json` that used it.

Listing meetings reads every `meeting.json`, which is fine for a personal app with hundreds of meetings.
