import shutil

from ..ai.minutes_writer import MinutesWriter
from ..core.clock import now, today
from ..core.errors import ConflictError, UpstreamError
from ..domain.meeting import Meeting, MeetingStatus
from ..domain.minutes import Minutes
from ..domain.session import Artifacts, MeetingSession
from ..infra.storage.local_archive import ArchiveError
from ..infra.storage.repositories import MeetingRepository
from ..ports import ArchiveStorage
from .extraction_service import ExtractionService
from .session_registry import SessionRegistry

# "review" too: after resolving a conflict the user regenerates so the minutes use the choice.
GENERATE_STATUSES = {MeetingStatus.PROCESSING, MeetingStatus.REVIEW}
EDIT_STATUSES = {MeetingStatus.REVIEW, MeetingStatus.ARCHIVED}


def _require_resolved(session: MeetingSession) -> None:
    open_ids = [c.id for c in session.extractions.open_conflicts()]
    if open_ids:
        raise ConflictError(f"Choose a value for every conflict first: {', '.join(open_ids)}.", code="UNRESOLVED_CONFLICTS")


def _require_minutes(session: MeetingSession) -> Minutes:
    if session.minutes is None:
        raise ConflictError("Minutes have not been generated yet.", code="MINUTES_NOT_READY")
    return session.minutes


class MinutesService:
    def __init__(
        self,
        registry: SessionRegistry,
        meetings: MeetingRepository,
        writer: MinutesWriter,
        extractions: ExtractionService,
        archive: ArchiveStorage,
    ):
        self._registry = registry
        self._meetings = meetings
        self._writer = writer
        self._extractions = extractions
        self._archive = archive

    def get(self, meeting_id: str) -> Minutes:
        session = self._registry.get(meeting_id)
        with session:
            return _require_minutes(session).model_copy(deep=True)

    def generate(self, meeting_id: str) -> Minutes:
        """Draft (or redraft) the minutes. Decisions, tasks and issues are the reviewed
        extractions; the LLM only writes the summary. Replaces any edited markdown."""
        session = self._registry.get(meeting_id)
        with session:
            session.meeting.require(GENERATE_STATUSES, "generate minutes")
            transcript = session.transcript_text
            if transcript is None:
                raise ConflictError("There is no transcript yet.", code="TRANSCRIPT_NOT_FOUND")
            meeting = session.meeting.model_copy()
            agenda = list(session.agenda)

        # The minutes must see every item, including sentences the live passes missed.
        self._extractions.extract_new(session)
        with session:
            _require_resolved(session)
            extractions = [item.model_copy(deep=True) for item in session.extractions.items]

        summary = self._writer.summarize(transcript, today(meeting.ended_at), agenda, meeting.language, extractions)

        with session:
            session.meeting.require(GENERATE_STATUSES, "generate minutes")  # it may have changed meanwhile
            minutes = self._draft(session.meeting, summary, session)
            session.path(Artifacts.MINUTES_DRAFT).write_text(minutes.markdown, encoding="utf-8")
            session.meeting.move_to(MeetingStatus.REVIEW)
            session.minutes = minutes
            self._meetings.save_minutes(session.meeting, minutes)
            return minutes.model_copy(deep=True)

    @staticmethod
    def _draft(meeting: Meeting, summary: str, session: MeetingSession) -> Minutes:
        # Re-read the ledger: a value chosen for a conflict while the LLM ran still counts.
        return Minutes.draft(
            meeting_id=meeting.id,
            topic=meeting.topic,
            meeting_date=today(meeting.ended_at),
            language=meeting.language,
            summary=summary,
            extractions=session.extractions.items,
            updated_at=now(),
        )

    def update(self, meeting_id: str, markdown: str) -> Minutes:
        """The user edits the markdown; allowed in review and after confirming."""
        session = self._registry.get(meeting_id)
        with session:
            session.meeting.require(EDIT_STATUSES, "edit the minutes")
            minutes = _require_minutes(session)
            minutes.markdown, minutes.updated_at = markdown, now()
            self._meetings.update_minutes_markdown(session.id, markdown, minutes.updated_at)
            return minutes.model_copy(deep=True)

    def confirm(self, meeting_id: str) -> Meeting:
        """Save the final document, archive the meeting folder, then close the meeting."""
        session = self._registry.get(meeting_id)
        with session:
            session.meeting.require({MeetingStatus.REVIEW}, "confirm the minutes")
            minutes = _require_minutes(session)
            _require_resolved(session)
            session.path(Artifacts.MINUTES_FINAL).write_text(minutes.markdown, encoding="utf-8")
            try:
                self._archive.archive(session.id, session.root)
            except ArchiveError as exc:
                raise UpstreamError(str(exc), code="ARCHIVE_FAILED") from exc

            updated_at = now()
            session.meeting.move_to(MeetingStatus.ARCHIVED)
            self._meetings.confirm_minutes(session.meeting, updated_at)
            minutes.status, minutes.updated_at = "confirmed", updated_at
            # The working files go only after the archive copy and the saved records succeeded.
            for folder in Artifacts.FOLDERS:
                shutil.rmtree(session.root / folder, ignore_errors=True)
            return session.meeting.model_copy()
