import threading
from pathlib import Path

from ..core.errors import NotFoundError
from ..domain.meeting import Meeting, MeetingStatus
from ..domain.session import Artifacts, MeetingSession
from ..infra.db.repositories import MeetingRepository


class SessionRegistry:
    """The meetings in memory (Identity Map): one MeetingSession per meeting id, loaded from
    the database on first use."""

    def __init__(self, repository: MeetingRepository, data_dir: Path):
        self.data_dir = data_dir
        self._repository = repository
        self._sessions: dict[str, MeetingSession] = {}
        self._lock = threading.Lock()

    def create(self, meeting: Meeting) -> MeetingSession:
        root = self.data_dir / meeting.id
        root.mkdir(parents=True)  # session.path() creates sub-folders on demand
        session = MeetingSession(meeting, root)
        with self._lock:
            self._sessions[meeting.id] = session
        return session

    def get(self, meeting_id: str) -> MeetingSession:
        with self._lock:
            session = self._sessions.get(meeting_id)
            if session is None:
                session = self._repository.load(meeting_id, self.data_dir)
                if session is None:
                    raise NotFoundError(f"No meeting with id {meeting_id}", code="MEETING_NOT_FOUND")
                self._recover(session)
                self._sessions[meeting_id] = session
            return session

    def all(self) -> list[MeetingSession]:
        with self._lock:
            return list(self._sessions.values())

    def _recover(self, session: MeetingSession) -> None:
        """A meeting saved as live means the server stopped mid-recording: keep what was
        recorded (processing) or start over (ready)."""
        meeting = session.meeting
        if not meeting.is_live:
            return
        has_audio = session.path(Artifacts.AUDIO).is_file()
        meeting.move_to(MeetingStatus.PROCESSING if has_audio or session.transcript_text else MeetingStatus.READY)
        self._repository.save(meeting)
