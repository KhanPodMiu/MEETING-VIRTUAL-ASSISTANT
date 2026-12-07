# 0003. Managed AI APIs, local storage

- Status: accepted
- Date: 2026-12-08

## Context

The app needs realtime speech-to-text in Vietnamese and English, and an LLM for agenda generation, agenda tracking,
item extraction, Q&A and minutes. It runs on a laptop with no GPU. The course version also archived confirmed
meetings to Supabase Storage and needed PostgreSQL credentials to start.

## Decision

- **Speech-to-text:** ElevenLabs realtime over WebSocket. The backend records the microphone and streams the audio.
- **LLM:** Groq (`openai/gpt-oss-20b`) through an OpenAI-compatible API, with OpenRouter as the fallback. Every
  answer must match a JSON schema; `ResilientLLMClient` retries Groq once, then tries OpenRouter.
- **Storage:** local by default. SQLite in the data folder (`MIA_DATA_DIR`, default `data/`), and confirmed meetings
  copied to `data/archive/<meeting_id>/`. PostgreSQL is used when `DATABASE_URL` is set.
- API keys come from `.env` or from the Settings page, which saves them to `data/settings.json`.

## Consequences

- The app works with three API keys and nothing else to install or host.
- Meeting audio and transcript text are sent to ElevenLabs, Groq and possibly OpenRouter. Users must accept that.
- Free tiers have rate limits; a failed live analysis is skipped and retried with the next sentences, so it never
  stops a recording.
- Cloud archiving (for example Supabase Storage) is not built in. It can be added as another `ArchiveStorage`
  implementation and wired in `container.py`.
