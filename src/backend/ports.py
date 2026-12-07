"""Interfaces the services depend on; infra/ holds the implementations (Strategy / Adapter).

Swap a provider by writing a new class with the same methods and wiring it in container.py.
"""

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Protocol


class LLMClient(Protocol):
    def complete(
        self, prompt: str, *, schema: dict | None = None, max_tokens: int = 512, temperature: float = 0.0
    ) -> str:
        """The model's text. With a JSON schema, text that already validates against it.
        Raises LLMCallError."""
        ...


class DocumentConverter(Protocol):
    supported_extensions: frozenset[str]

    def to_markdown(self, content: bytes, extension: str) -> str:
        """Raises ConversionError when the file cannot be read."""
        ...


class ArchiveStorage(Protocol):
    def archive(self, meeting_id: str, directory: Path) -> Path | str:
        """Keep a copy of a confirmed meeting's folder; returns where it went. Raises ArchiveError."""
        ...


# Receives every event the transcriber produces: {"type": ..., ...}.
EventSink = Callable[[dict], Awaitable[None]]


class RealtimeTranscriber(Protocol):
    async def stream(
        self,
        on_event: EventSink,
        language: str,
        stop: asyncio.Event,
        pause: asyncio.Event,
        audio_path: Path | None = None,
    ) -> str:
        """Capture the microphone and transcribe it until `stop` is set. Returns the committed text."""
        ...
