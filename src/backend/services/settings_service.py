"""The API keys the backend needs, entered in the app instead of a .env file.

A saved key is written to <data dir>/settings.json (owner-only) and put in os.environ, where the
providers read it at call time, so it works without a restart. It wins over a value from .env;
removing it brings the .env value back. A value is never sent back to the client.
"""

import json
import logging
import os
import threading
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from ..core.errors import BadRequestError

LOGGER = logging.getLogger(__name__)

# Only these names can be written: a request must never set an arbitrary environment variable.
KEY_NAMES = ("ELEVENLABS_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY")
MAX_KEY_LENGTH = 512


class SettingKey(BaseModel):
    name: str
    is_set: bool
    source: Literal["settings", "env"] | None  # "settings" = saved in the app, "env" = .env or the shell
    hint: str | None  # "…" and the last 4 characters, to tell two keys apart


def _invalid(value: str) -> bool:
    return not value or len(value) > MAX_KEY_LENGTH or any(c.isspace() or not c.isprintable() for c in value)


class SettingsService:
    def __init__(self, data_dir: Path):
        self._path = data_dir / "settings.json"
        self._original: dict[str, str | None] = {}  # os.environ values a saved key replaced
        self._lock = threading.Lock()

    def apply_saved(self) -> None:
        """Called once at startup, so keys saved earlier are in place before the first request."""
        with self._lock:
            self._apply(self._read())

    def view(self) -> list[SettingKey]:
        with self._lock:
            return self._view(self._read())

    def update(self, values: dict[str, str | None]) -> list[SettingKey]:
        """A string saves the key, None removes the saved one."""
        unknown = sorted(set(values) - set(KEY_NAMES))
        if unknown:
            raise BadRequestError(f"Unknown setting: {', '.join(unknown)}")
        cleaned = {name: value.strip() if value is not None else None for name, value in values.items()}
        bad = sorted(name for name, value in cleaned.items() if value is not None and _invalid(value))
        if bad:
            raise BadRequestError(f"Not a valid key: {', '.join(bad)}")  # names only, never the value
        with self._lock:
            saved = self._read()
            for name, value in cleaned.items():
                if value is None:
                    saved.pop(name, None)
                else:
                    saved[name] = value
            self._write(saved)
            self._apply(saved)
            return self._view(saved)

    def _read(self) -> dict[str, str]:
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            LOGGER.warning("Could not read %s; ignoring it", self._path.name)  # never log the content
            return {}
        return {n: data[n] for n in KEY_NAMES if isinstance(data.get(n), str) and data[n]}

    def _write(self, saved: dict[str, str]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp = self._path.with_suffix(".tmp")
        # Owner-only from the start, so the keys are never readable by others, even briefly.
        descriptor = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            json.dump(saved, file)
        os.replace(temp, self._path)

    def _apply(self, saved: dict[str, str]) -> None:
        for name in KEY_NAMES:
            if name in saved:
                self._original.setdefault(name, os.environ.get(name))
                os.environ[name] = saved[name]
            elif name in self._original:
                previous = self._original.pop(name)
                if previous is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = previous

    @staticmethod
    def _view(saved: dict[str, str]) -> list[SettingKey]:
        keys = []
        for name in KEY_NAMES:
            value = os.environ.get(name, "").strip()
            keys.append(
                SettingKey(
                    name=name,
                    is_set=bool(value),
                    source="settings" if name in saved else "env" if value else None,
                    hint=f"…{value[-4:]}" if value and len(value) >= 12 else None,
                )
            )
        return keys
