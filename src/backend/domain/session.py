import threading
from pathlib import Path

from .agenda import AgendaItem, AgendaState
from .document import StoredDocument
from .extraction import ExtractionLedger
from .meeting import Meeting, PreviousMeetingContext
from .minutes import Minutes
from .transcript import Segment


class Artifacts:
    """Files a meeting keeps under its data folder (relative paths)."""

    AUDIO = "during_meeting/audio/record.wav"
    TRANSCRIPT = "during_meeting/transcript/transcript.txt"
    # One line per committed sentence, written as it arrives: id, start_seconds, text (tab separated).
    LIVE_TRANSCRIPT = "during_meeting/transcript/transcript_live.tsv"
    MINUTES_DRAFT = "post_meeting/meeting_minutes/minutes_draft.md"
    MINUTES_FINAL = "post_meeting/meeting_minutes/minutes_final.md"
    # The folders above, removed once the meeting is archived (its JSON records stay).
    FOLDERS = ("during_meeting", "post_meeting")


class MeetingSession:
    """Everything known about one meeting while the server runs (the aggregate root).

    Use `with session:` to read or change it, and release the lock before slow calls
    (LLM, speech-to-text) so other requests for the meeting are not blocked.
    """

    QA_HISTORY_TURNS = 6

    def __init__(self, meeting: Meeting, root: Path):
        self.meeting = meeting
        self.root = root
        self.documents: list[StoredDocument] = []
        self.agenda: list[AgendaItem] = []
        self.transcript: list[Segment] = []
        self.transcript_text: str | None = None
        self.extractions = ExtractionLedger(meeting.id)
        self.minutes: Minutes | None = None
        self.previous_context: PreviousMeetingContext | None = None
        self.qa_history: list[dict] = []  # {question, answer}, newest last
        self._lock = threading.RLock()

    @property
    def id(self) -> str:
        return self.meeting.id

    def path(self, artifact: str) -> Path:
        """Absolute path for an artifact; its folder is created so callers can just write."""
        path = self.root / artifact
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def remember_answer(self, question: str, answer: str) -> None:
        self.qa_history = (self.qa_history + [{"question": question, "answer": answer}])[-self.QA_HISTORY_TURNS :]

    def reset_transcript(self) -> None:
        """A new live run replaces the old sentences and everything built from them."""
        self.transcript = []
        self.transcript_text = None
        self.extractions.reset()
        for item in self.agenda:
            item.state, item.started_at, item.ended_at = AgendaState.NOT_DISCUSSED, None, None

    def __enter__(self) -> "MeetingSession":
        self._lock.acquire()
        return self

    def __exit__(self, *exc) -> bool:
        self._lock.release()
        return False
