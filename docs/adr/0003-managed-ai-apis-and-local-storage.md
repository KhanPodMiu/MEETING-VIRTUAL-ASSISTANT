# 0003. Managed AI APIs, local file storage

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
- **Storage:** files only, no database. Every record is a JSON file in the data folder (`MIA_DATA_DIR`, default
  `data/`), next to the meeting's recording and text files; confirmed meetings are copied to
  `data/archive/<meeting_id>/`.
- API keys come from `.env` or from the Settings page, which saves them to `data/settings.json`.

## Consequences

- The app works with three API keys and nothing else to install or host. The data can be read, backed up or
  moved by copying a folder.
- No queries, transactions or concurrent writers across processes: one backend owns the folder. Listing meetings
  reads every `meeting.json`, which suits a personal app but not thousands of meetings.
- Meeting audio and transcript text are sent to ElevenLabs, Groq and possibly OpenRouter. Users must accept that.
- Free tiers have rate limits; a failed live analysis is skipped and retried with the next sentences, so it never
  stops a recording.
- Cloud archiving (for example Supabase Storage) is not built in. It can be added as another `ArchiveStorage`
  implementation and wired in `container.py`.
