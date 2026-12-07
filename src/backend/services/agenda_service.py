from pydantic import BaseModel

from ..ai.agenda_generator import AgendaGenerator
from ..domain import agenda as agenda_rules
from ..domain.agenda import AgendaEdit, AgendaItem, DroppedItem
from ..domain.meeting import MeetingStatus
from ..infra.storage.repositories import MeetingRepository
from .session_registry import SessionRegistry

# The agenda can be (re)generated or (re)confirmed until the meeting starts.
EDITABLE = {MeetingStatus.DRAFT, MeetingStatus.READY}


class AgendaProposal(BaseModel):
    items: list[AgendaItem]
    dropped: list[DroppedItem]
    total_estimated_minutes: int
    duration_minutes: int


class AgendaService:
    def __init__(self, registry: SessionRegistry, meetings: MeetingRepository, generator: AgendaGenerator):
        self._registry = registry
        self._meetings = meetings
        self._generator = generator

    def get(self, meeting_id: str) -> list[AgendaItem]:
        session = self._registry.get(meeting_id)
        with session:
            return [item.model_copy() for item in session.agenda]

    def generate(self, meeting_id: str) -> AgendaProposal:
        """A proposed agenda (status draft). Nothing is official until the user confirms it."""
        session = self._registry.get(meeting_id)
        with session:
            session.meeting.require(EDITABLE, "change the agenda")
            meeting = session.meeting.model_copy()
            documents = list(session.documents)
            previous = session.previous_context
        # The server may have restarted since the meeting was created.
        if meeting.previous_meeting_id is not None and previous is None:
            previous = self._meetings.previous_context(meeting.previous_meeting_id)

        # The LLM call can take seconds, so it runs outside the session lock.
        candidates = self._generator.generate(meeting, documents, previous)
        items, dropped = agenda_rules.propose(candidates, meeting.id, meeting.duration_minutes)

        with session:
            session.meeting.require(EDITABLE, "change the agenda")  # it may have changed meanwhile
            session.previous_context = previous
            session.meeting.move_to(MeetingStatus.DRAFT)  # a new proposal is not confirmed yet
            session.agenda = items
            self._meetings.replace_agenda(session.meeting, items)
        return AgendaProposal(
            items=items,
            dropped=dropped,
            total_estimated_minutes=sum(item.estimated_minutes or 0 for item in items),
            duration_minutes=meeting.duration_minutes,
        )

    def confirm(self, meeting_id: str, edits: list[AgendaEdit]) -> list[AgendaItem]:
        """The user's (edited) agenda; the meeting becomes ready to start."""
        session = self._registry.get(meeting_id)
        with session:
            session.meeting.require(EDITABLE, "change the agenda")
            session.agenda = agenda_rules.confirm(session.agenda, edits, session.id)
            session.meeting.move_to(MeetingStatus.READY)
            self._meetings.replace_agenda(session.meeting, session.agenda)
            return [item.model_copy() for item in session.agenda]
