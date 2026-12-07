from __future__ import annotations  # a method named `list` would shadow list[...] in annotations on Python 3.13

from ..ai.item_extractor import ItemExtractor
from ..core.clock import today
from ..core.errors import AppError, ConflictError, InvalidStateError, NotFoundError, UnprocessableError
from ..domain.extraction import TYPES, Conflict, Event, Extraction
from ..domain.meeting import LIVE_STATUSES, MeetingStatus
from ..domain.session import MeetingSession
from .session_registry import SessionRegistry

# After the recording stops, reading the extractions also covers sentences the live passes missed.
DONE_STATUSES = frozenset({MeetingStatus.PROCESSING, MeetingStatus.REVIEW, MeetingStatus.ARCHIVED})
# Choices are allowed while the meeting runs and until the minutes are confirmed.
RESOLVABLE_STATUSES = LIVE_STATUSES | {MeetingStatus.PROCESSING, MeetingStatus.REVIEW}


class ExtractionService:
    def __init__(self, registry: SessionRegistry, extractor: ItemExtractor):
        self._registry = registry
        self._extractor = extractor

    def extract_new(self, session: MeetingSession) -> list[Event]:
        """Ask the LLM about the sentences no pass covered yet and merge the answer.

        Blocking (LLM call outside the lock); returns the events for the live socket. The merge
        goes into the CURRENT ledger, so a conflict the user resolved meanwhile is kept.
        """
        with session:
            segments = list(session.transcript)
            cursor = session.extractions.cursor
            captured = list(session.extractions.items)
            agenda = list(session.agenda)
            meeting = session.meeting.model_copy()
        if cursor >= len(segments):
            return []
        raw = self._extractor.propose(segments, cursor, captured, today(meeting.ended_at), agenda, meeting.language)
        with session:
            return session.extractions.merge(raw, segments, {i.id for i in session.agenda}, len(segments))

    def list(self, meeting_id: str, types: str | None) -> list[Extraction]:
        """During the meeting: what the live passes captured. After it: the first read also covers
        the sentences not reached yet. `types`: comma-separated, optional."""
        wanted = None
        if types:
            wanted = {part.strip() for part in types.split(",")}
            if not wanted <= set(TYPES):
                raise UnprocessableError(f"type must be among: {', '.join(TYPES)}", code="INVALID_TYPE")

        session = self._registry.get(meeting_id)
        with session:
            meeting = session.meeting
            if meeting.status not in LIVE_STATUSES | DONE_STATUSES:
                raise InvalidStateError(f"Extractions exist once the meeting has started (current: '{meeting.status}').")
            done, has_segments = meeting.status in DONE_STATUSES, bool(session.transcript)
        if done:
            if not has_segments:
                raise ConflictError("There are no transcript segments yet.", code="TRANSCRIPT_NOT_FOUND")
            self.extract_new(session)
        with session:
            items = [item.model_copy(deep=True) for item in session.extractions.items]
        return [item for item in items if wanted is None or item.type in wanted]

    def conflicts(self, meeting_id: str) -> list[Conflict]:
        session = self._registry.get(meeting_id)
        with session:
            return [c.model_copy(deep=True) for c in session.extractions.conflicts]

    def resolve(self, meeting_id: str, conflict_id: str, chosen_value: str) -> Conflict:
        session = self._registry.get(meeting_id)
        with session:
            session.meeting.require(RESOLVABLE_STATUSES, "resolve a conflict")
            try:
                conflict = session.extractions.resolve(conflict_id, chosen_value, session.transcript)
            except LookupError:
                raise NotFoundError(f"No conflict with id {conflict_id}", code="CONFLICT_NOT_FOUND") from None
            except RuntimeError:
                raise ConflictError(f"Conflict {conflict_id} is already resolved.", code="CONFLICT_ALREADY_RESOLVED") from None
            except ValueError:
                raise AppError("chosen_value must be one of the conflict's options.", code="INVALID_CHOICE", status=422) from None
            return conflict.model_copy(deep=True)
