from datetime import datetime


def now() -> str:
    """ISO 8601 with the local UTC offset, e.g. 2026-10-28T16:30:00+07:00."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def today(iso_timestamp: str | None = None) -> str:
    """The YYYY-MM-DD part of a timestamp, or of now."""
    return (iso_timestamp or now())[:10]
