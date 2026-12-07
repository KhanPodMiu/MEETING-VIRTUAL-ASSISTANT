from time import monotonic

from pydantic import BaseModel

# Design assumption, not a measured value: below this a segment is flagged for review.
LOW_CONFIDENCE_THRESHOLD = 0.6


class Segment(BaseModel):
    """One committed sentence of the transcript."""

    id: str
    meeting_id: str
    start_seconds: float | None  # None when the provider gave no time; never guessed
    end_seconds: float | None
    speaker: str | None
    text: str
    language: str | None
    confidence: float | None
    is_low_confidence: bool

    @classmethod
    def create(
        cls,
        meeting_id: str,
        index: int,
        text: str,
        language: str | None,
        start_seconds: float | None = None,
        end_seconds: float | None = None,
        speaker: str | None = None,
        confidence: float | None = None,
    ) -> "Segment":
        return cls(
            id=f"seg_{index:03d}",
            meeting_id=meeting_id,
            start_seconds=start_seconds,
            end_seconds=end_seconds,
            speaker=speaker,
            text=text,
            language=language,
            confidence=confidence,
            # Unknown confidence is not "low": the flag never guesses.
            is_low_confidence=confidence is not None and confidence < LOW_CONFIDENCE_THRESHOLD,
        )


def index_by_id(segments: list[Segment]) -> dict[str, Segment]:
    return {segment.id: segment for segment in segments}


def render_lines(segments: list[Segment]) -> str:
    """`[seg_001] text` lines, the form every prompt cites segments by."""
    return "\n".join(f"[{s.id}] {s.text}" for s in segments)


class ActiveClock:
    """Seconds since the meeting started, excluding paused time."""

    def __init__(self, now=monotonic):
        self._now = now
        self._started: float | None = None
        self._paused_total = 0.0
        self._paused_since: float | None = None

    def start(self) -> None:
        self._started = self._now()

    def pause(self) -> None:
        if self._started is not None and self._paused_since is None:
            self._paused_since = self._now()

    def resume(self) -> None:
        if self._paused_since is not None:
            self._paused_total += self._now() - self._paused_since
            self._paused_since = None

    def seconds(self) -> float | None:
        if self._started is None:
            return None
        now = self._paused_since if self._paused_since is not None else self._now()
        return now - self._started - self._paused_total
