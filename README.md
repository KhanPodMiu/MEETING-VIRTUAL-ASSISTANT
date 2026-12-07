# DocuMeet

A desktop assistant for the person running a meeting, across three stages:

- **Before:** upload documents (`.md`, `.txt`, `.pdf`, `.docx`), list the points you plan to raise, and get a
  proposed agenda that fits the time you have. Items left open in a previous meeting can come back.
- **During:** live transcript in Vietnamese or English, each agenda item tracked as it is discussed, decisions,
  action items and open issues captured with the sentence they came from, conflicting owners or deadlines
  flagged for you to settle, and an assistant you can ask about the meeting so far.
- **After:** minutes generated from the transcript, edited in Markdown, confirmed, archived and filed into
  workspaces.

Everything the assistant claims from the meeting points back to the transcript lines it came from.

```mermaid
flowchart LR
    App["Electron app<br/>src/desktop"] -- "REST + WebSocket" --> API["Python backend<br/>src/backend (FastAPI)"]
    API -- realtime STT --> EL["ElevenLabs"]
    API -- LLM --> LLM["Groq, OpenRouter fallback"]
    API --> Data[("data/<br/>SQLite, meeting folders, archive")]
```

## Run it

**Requires** Python 3.13+, Node.js 22+, a microphone, and API keys for
[ElevenLabs](https://elevenlabs.io) and [Groq](https://groq.com) ([OpenRouter](https://openrouter.ai) is optional,
used as a fallback). Keys can go in `.env` or be typed in the app under **Settings**.

```bash
cp .env.example .env          # optional: fill in the keys here, or later in Settings

python -m venv .venv
source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e .

cd src/desktop
npm install
npm start                     # builds the UI and opens the app; it starts the backend itself
```

`npm run dev` opens the app with hot reload for the UI instead.

Data is stored in `data/` at the repository root: a SQLite database, one folder per meeting, and confirmed
meetings under `data/archive/`. Set `MIA_DATA_DIR` to store it elsewhere, or `DATABASE_URL` to use PostgreSQL.

### Backend in Docker

The container runs the backend only; the desktop app connects to it.

```bash
docker compose up --build                        # backend on http://127.0.0.1:8000
cd src/desktop && MIA_BACKEND_URL=http://127.0.0.1:8000 npm start
```

The backend records the microphone, so the container needs a PulseAudio server from the host:

| Host | Setup | `.env` |
|---|---|---|
| Windows (Docker Desktop + WSL2) | Nothing, WSLg provides it | leave `PULSE_SERVER`, `PULSE_DIR` empty |
| macOS (Docker Desktop) | `brew install pulseaudio`, then `pulseaudio --load="module-native-protocol-tcp auth-ip-acl=127.0.0.1;172.16.0.0/12;192.168.0.0/16 auth-anonymous=1" --exit-idle-time=-1 --daemon`, and allow Microphone for your terminal in System Settings → Privacy & Security | `PULSE_SERVER=tcp:host.docker.internal:4713`<br>`PULSE_DIR=/tmp/documeet-pulse` |
| Linux (Docker Engine) | PulseAudio or PipeWire-pulse running for your user | `PULSE_SERVER=unix:/mnt/wslg/native`<br>`PULSE_DIR=/run/user/1000/pulse`<br>`APP_UID=1000` (both from `id -u`) |

Check: `docker exec documeet-app python -c "import sounddevice as sd; print(sd.query_devices())"` must list an
input device. Without one, recording fails with `Error querying device -1`.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `ELEVENLABS_API_KEY` | | Speech-to-text |
| `GROQ_API_KEY` | | Main LLM |
| `OPENROUTER_API_KEY` | | Fallback LLM (optional) |
| `MIA_DATA_DIR` | `data` | Database, meeting folders, archive, saved settings |
| `DATABASE_URL` | SQLite in `MIA_DATA_DIR` | e.g. `postgresql+psycopg://…` |
| `SQLALCHEMY_ECHO` | `false` | Log SQL statements |
| `MIA_CORS_ORIGINS` | `app://documeet,http://localhost:5173` | Origins allowed to call the backend |
| `MIA_BACKEND_URL` | | Desktop app only: use this backend instead of starting one |
| `MIA_PYTHON` | `.venv` Python | Desktop app only: the Python that runs the backend |
| `PULSE_SERVER`, `PULSE_DIR` | | Docker only, see above |

## Documentation

- [Architecture](docs/architecture.md): processes, backend layers, design patterns, live pipeline, data model
- [API contract](docs/api-contract.md): REST endpoints, WebSocket events, error codes
- [Conventions](docs/conventions.md): code rules and how to add an endpoint, a provider or a page
- [Decisions](docs/adr/): why the backend is layered, why Electron only, why managed AI APIs

Check the backend with `ruff check src/backend` (also run in CI).

## Credits

DocuMeet started as a group project for the course CSC10014 (Computational Thinking), domain D, Meeting
Intelligence Assistant, by Võ Lê Nam Khánh Ann (leader), Ngô Phước Toàn (vice-leader), Nguyễn Thành Tài,
Nguyễn Cao An Bình, Đoàn Khánh Hưng and Bùi Đăng Khôi. This repository is a personal fork that restructures it.
