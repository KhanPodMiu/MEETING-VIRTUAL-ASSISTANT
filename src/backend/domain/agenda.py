from enum import StrEnum
from typing import Literal, Protocol

from pydantic import BaseModel

from . import evidence as ev
from .transcript import Segment, index_by_id

Source = Literal["planned_point", "document", "carry_over", "manual"]
# Used when the generator gave an item no time.
DEFAULT_MINUTES = 10


class AgendaState(StrEnum):
    NOT_DISCUSSED = "not_discussed"
    IN_PROGRESS = "in_progress"
    DISCUSSED = "discussed"
    CONCLUDED = "concluded"


class AgendaItem(BaseModel):
    id: str
    meeting_id: str
    title: str
    description: str | None = None
    source: Source
    # Prioritisation scores are not computed yet; kept so the schema does not change when they are.
    importance: int | None = None
    urgency: int | None = None
    relevance: int | None = None
    priority_score: float | None = None
    estimated_minutes: int | None = None
    order: int  # position in the agenda, starts at 1
    state: AgendaState = AgendaState.NOT_DISCUSSED
    started_at: str | None = None
    ended_at: str | None = None
    needs_confirmation: bool = True  # True until the user confirms the agenda


class DroppedItem(BaseModel):
    title: str
    reason: str  # "exceeds_remaining_time"
    estimated_minutes: int | None


class TopicCandidate(BaseModel):
    """A topic the generator proposed, before it gets an id and a place."""

    title: str
    source: Source
    estimated_minutes: int | None = None


class AgendaEdit(Protocol):
    id: str | None
    title: str
    estimated_minutes: int
    order: int


def propose(candidates: list[TopicCandidate], meeting_id: str, duration: int) -> tuple[list[AgendaItem], list[DroppedItem]]:
    """Keep candidates in order while they fit the meeting length; the rest are dropped."""
    remaining = duration
    items: list[AgendaItem] = []
    dropped: list[DroppedItem] = []
    for candidate in candidates:
        minutes = candidate.estimated_minutes or DEFAULT_MINUTES
        if minutes > remaining:
            dropped.append(DroppedItem(title=candidate.title, reason="exceeds_remaining_time", estimated_minutes=minutes))
            continue
        remaining -= minutes
        order = len(items) + 1
        items.append(
            AgendaItem(
                id=f"agd_{order:03d}",
                meeting_id=meeting_id,
                title=candidate.title,
                source=candidate.source,
                estimated_minutes=minutes,
                order=order,
            )
        )
    return items, dropped


def confirm(proposed: list[AgendaItem], edits: list[AgendaEdit], meeting_id: str) -> list[AgendaItem]:
    """The agenda as the user confirmed it. Fields the user cannot edit (source) come from the proposal."""
    by_id = {item.id: item for item in proposed}
    saved: list[AgendaItem] = []
    for edit in sorted(edits, key=lambda e: e.order):
        base = by_id.get(edit.id)
        order = len(saved) + 1
        fields = {
            "title": edit.title,
            "estimated_minutes": edit.estimated_minutes,
            "order": order,
            "needs_confirmation": False,
        }
        if base is not None:
            saved.append(base.model_copy(update=fields))
        else:  # added by hand in the UI
            saved.append(AgendaItem(id=f"agd_m{order:03d}", meeting_id=meeting_id, source="manual", **fields))
    return saved


class AgendaStateMachine:
    """not_discussed -> in_progress -> discussed -> concluded, plus discussed -> in_progress (reopened).

    The backend owns the state; the UI only renders it. A weak signal never moves an item.
    """

    ALLOWED = frozenset(
        {
            (AgendaState.NOT_DISCUSSED, AgendaState.IN_PROGRESS),
            (AgendaState.IN_PROGRESS, AgendaState.DISCUSSED),
            (AgendaState.DISCUSSED, AgendaState.CONCLUDED),
            (AgendaState.DISCUSSED, AgendaState.IN_PROGRESS),
        }
    )

    @classmethod
    def transition(
        cls, item: AgendaItem, to_state: str, segment_ids: list[str], quote: str, by_id: dict[str, Segment], at: str
    ) -> dict | None:
        """Move the item and return the agenda.item_state event data, or None when nothing changed:
        the move is not allowed, or the evidence is missing, not verbatim or low confidence."""
        if to_state not in AgendaState.__members__.values() or (item.state, to_state) not in cls.ALLOWED:
            return None
        if not ev.verify(segment_ids, quote, by_id) or ev.is_low_confidence(segment_ids, by_id):
            return None

        from_state = item.state
        item.state = AgendaState(to_state)
        if item.state is AgendaState.IN_PROGRESS:
            if item.started_at is None:
                item.started_at = at
            item.ended_at = None  # reopened
        else:
            item.ended_at = at
        return {
            "agenda_item_id": item.id,
            "from": from_state,
            "to": item.state,
            "evidence": {"segment_ids": list(segment_ids), "quote": quote},
        }

    @classmethod
    def apply(
        cls, agenda: list[AgendaItem], proposals: list[dict], segments: list[Segment], at: str, new_ids: set[str]
    ) -> list[dict]:
        """Apply LLM-proposed transitions in order; return the events that really happened.

        A proposal must cite at least one of new_ids (the lines this check is about), so an old
        line (e.g. "let's come back to it later") cannot trigger a change twice.
        """
        by_id = index_by_id(segments)
        items = {item.id: item for item in agenda}
        events = []
        for proposal in proposals:
            item = items.get(proposal.get("agenda_item_id"))
            segment_ids = proposal.get("segment_ids") or []
            if item is None or not new_ids & set(segment_ids):
                continue
            event = cls.transition(item, proposal.get("to_state"), segment_ids, proposal.get("quote") or "", by_id, at)
            if event is not None:
                events.append(event)
        return events
