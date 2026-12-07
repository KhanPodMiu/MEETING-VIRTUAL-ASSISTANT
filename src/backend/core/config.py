import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

_TRUE = {"1", "true", "yes", "on"}
# The Electron renderer origin, plus the Vite dev server Electron loads during `npm run dev`.
DEFAULT_CORS_ORIGINS = ("app://documeet", "http://localhost:5173")


@dataclass(frozen=True)
class Config:
    data_dir: Path
    database_url: str
    sql_echo: bool
    cors_origins: tuple[str, ...]

    @classmethod
    def from_env(cls) -> "Config":
        load_dotenv()
        # Relative "data" depends on the folder the server starts in (the desktop app starts it at the repo root).
        data_dir = Path(os.getenv("MIA_DATA_DIR", "data"))
        data_dir.mkdir(parents=True, exist_ok=True)
        origins = os.getenv("MIA_CORS_ORIGINS")
        return cls(
            data_dir=data_dir,
            # Local SQLite by default; set DATABASE_URL to use PostgreSQL instead.
            database_url=os.getenv("DATABASE_URL", "").strip() or f"sqlite:///{(data_dir / 'documeet.db').resolve()}",
            sql_echo=os.getenv("SQLALCHEMY_ECHO", "false").strip().lower() in _TRUE,
            cors_origins=tuple(o.strip() for o in origins.split(",")) if origins else DEFAULT_CORS_ORIGINS,
        )
