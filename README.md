# DocuMeet - Meeting Intelligence Assistant

**Course:** CSC10014 — Computational Thinking 

**Domain:** D — Meeting Intelligence Assistant

An end-to-end virtual assistant that supports meeting leaders on document-managing responsibility across three stages: **Pre-Meeting** (document ingestion & agenda generation), **During-Meeting** (live recording, transcription, agenda tracking & Q&A), and **Post-Meeting** (structured minutes, action-item extraction, conflict resolution & workspace archiving).

---

## Team Members

| Full Name | Student ID | Role | Email |
| :--- | :--- | :--- | :--- |
| Võ Lê Nam Khánh Ann | 25127274 | Leader | vlnkann2536@clc.fitus.edu.vn |
| Ngô Phước Toàn | 25127522 | Vice-Leader | nptoan2527@clc.fitus.edu.vn |
| Nguyễn Thành Tài | 25127134 | Member | nttai2516@clc.fitus.edu.vn |
| Nguyễn Cao An Bình | 25127183 | Member | ncabinh2536@clc.fitus.edu.vn |
| Đoàn Khánh Hưng | 25127195 | Member | dkhung2502@clc.fitus.edu.vn |
| Bùi Đăng Khôi | 25127203 | Member | bdkhoi2531@clc.fitus.edu.vn |

---

## System Architecture

```mermaid
flowchart LR
    subgraph Clients["Clients"]
        WEB["Web UI (HTML/CSS/JS + Vite)"]
        DESKTOP["Desktop App (Electron)"]
    end

    subgraph Backend["Backend Modular Monolith (Python / FastAPI)"]
        API["REST API (/api/v1/*) & WebSocket (/ws)"]
        CTX["meeting_manager & context"]
        AUDIO["audio & speech_to_text"]
        DOC["document & text_chunking"]
        AGENDA["agenda_extractor & agenda_tracker (FSM)"]
        AI["extraction, minutes_extractor & meeting_qa"]
        DB["database (SQLAlchemy Repository & Storage)"]
    end

    subgraph External["External APIs & Persistence"]
        EL["ElevenLabs API (STT & Diarization)"]
        GROQ["Groq API / OpenRouter (LLM)"]
        PG[("Supabase PostgreSQL")]
        BUCKET[("Supabase Storage")]
        LOCAL[("Local data/ (Active Session & Settings)")]
    end

    WEB -->|"REST / WS"| API
    DESKTOP -->|"REST / WS"| API

    API --> CTX
    API --> AUDIO
    API --> DOC
    API --> AGENDA
    API --> AI
    API --> DB

    AUDIO --> EL
    AGENDA --> GROQ
    AI --> GROQ
    CTX --> LOCAL
    DB --> PG
    DB --> BUCKET
```

---

## Entity-Relationship Diagram (ERD)

```mermaid
erDiagram
    workspaces ||--o{ meetings : "groups"
    meetings |o--o{ meetings : "follows_up"
    meetings ||--o{ documents : "has"
    meetings ||--o{ agenda_items : "has"
    meetings ||--o| transcripts : "has"
    meetings ||--o| meeting_minutes : "produces"
    meetings ||--o{ action_items : "tracks"

    workspaces {
        varchar id PK
        varchar name
        varchar icon
        varchar color
        varchar created_at
    }

    meetings {
        varchar id PK
        text topic
        varchar language
        int duration_minutes
        varchar status
        jsonb planned_points
        varchar previous_meeting_id FK
        varchar workspace_id FK
        varchar created_at
        varchar started_at
        varchar ended_at
    }

    documents {
        varchar meeting_id PK,FK
        varchar id PK
        varchar filename
        varchar mime_type
        int size_bytes
        varchar uploaded_at
        text text
        jsonb headings
    }

    agenda_items {
        varchar meeting_id PK,FK
        varchar id PK
        text title
        text description
        varchar source
        int importance
        int urgency
        int relevance
        float priority_score
        int estimated_minutes
        int order_index
        varchar state
        varchar started_at
        varchar ended_at
        bool needs_confirmation
    }

    transcripts {
        varchar meeting_id PK,FK
        jsonb segments
        text full_text
        varchar updated_at
    }

    meeting_minutes {
        varchar meeting_id PK,FK
        varchar status
        text summary
        jsonb decisions
        jsonb unresolved_issues
        text markdown
        varchar updated_at
    }

    action_items {
        int id PK
        varchar meeting_id FK
        int position
        text task
        varchar assignee
        varchar due
        text quote
        varchar status
    }
```

---

## Quick Start

### Prerequisites
- **Python >= 3.13**, **Node.js >= 22** *(or **Docker Desktop**)*
- API keys: `ELEVENLABS_API_KEY`, `GROQ_API_KEY`, `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_API_KEY` *(AI keys can also be entered later in UI **Settings**)*

### 1. Configure Environment
```bash
cp .env.example .env  
# Fill in your keys in .env
```

### 2. Run Locally (Web UI)
```bash
# Terminal 1 — Backend (http://127.0.0.1:8000)
python -m venv .venv
source .venv/bin/activate        
pip install -e .
uvicorn src.backend.main:app --reload --port 8000

# Terminal 2 — Frontend (http://localhost:5173)
cd src/frontend && npm install && npm run dev
```

### 3. Run Desktop App (Electron)
*(Requires `.venv` and `pip install -e .` from step 2 — Electron auto-starts the backend)*
```bash
cd src/desktop && npm install && npm start
```

### 4. Run with Docker
```bash
docker compose up --build    # http://127.0.0.1:8000
```
The container records through PulseAudio, so it needs a PulseAudio server from the host:

| Host | Setup | `.env` |
|---|---|---|
| Windows (Docker Desktop + WSL2) | Nothing, WSLg provides it | leave `PULSE_SERVER`, `PULSE_DIR` empty |
| macOS (Docker Desktop) | `brew install pulseaudio`, then `pulseaudio --load="module-native-protocol-tcp auth-ip-acl=127.0.0.1;172.16.0.0/12;192.168.0.0/16 auth-anonymous=1" --exit-idle-time=-1 --daemon`, and allow Microphone for your terminal in System Settings → Privacy & Security | `PULSE_SERVER=tcp:host.docker.internal:4713`<br>`PULSE_DIR=/tmp/documeet-pulse` |
| Linux (Docker Engine) | PulseAudio or PipeWire-pulse running for your user | `PULSE_SERVER=unix:/mnt/wslg/native`<br>`PULSE_DIR=/run/user/1000/pulse` (your UID) |

Check: `docker exec documeet-app python -c "import sounddevice as sd; print(sd.query_devices())"` must list an input device. Without one, recording fails with `Error querying device -1`.

---
