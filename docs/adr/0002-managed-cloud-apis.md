# ADR-0002: Use Managed Cloud APIs (ElevenLabs, Groq, Supabase)

- **Status:** Accepted

## Context
The assistant requires speech-to-text with speaker diarization, low-latency LLM inference, and persistent cloud storage. The team has no dedicated GPU servers, and running local AI models (e.g., Whisper, Ollama) on student laptops leads to high CPU/RAM usage and inconsistent behavior across machines.

## Decision
Offload AI inference and backend infrastructure to managed third-party APIs:
- **ElevenLabs:** Speech-to-text transcription and speaker diarization.
- **Groq:** Fast LLM inference for agenda/minutes extraction and meeting Q&A (with OpenRouter as optional fallback).
- **Supabase:** Managed database and file storage.

## Alternatives Considered
- **Local AI models (Whisper + Ollama):** Zero API cost, but too heavy for standard laptops during live recording and hard to standardize across the team.
- **Self-hosted cloud VM (AWS/GCP):** Requires budget, DevOps setup, and ongoing server maintenance.

## Consequences
- **(+)** High transcription/LLM quality and low latency on any developer laptop.
- **(+)** Zero server provisioning or GPU management.
- **(-)** Requires an active internet connection and valid API keys.
- **(-)** Subject to external rate limits, quotas, and third-party availability.
