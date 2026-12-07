from enum import StrEnum
from typing import Literal

from pydantic import BaseModel

from ..core.errors import InvalidStateError

Language = Literal["vi", "en"]


class MeetingStatus(StrEnum):
    DRAFT = "draft"  # agenda proposed, not confirmed
    READY = "ready"  # agenda confirmed
    LIVE = "live"
    PAUSED = "paused"
    PROCESSING = "processing"  # recording done, minutes not drafted
    REVIEW = "review"  # minutes drafted
    ARCHIVED = "archived"  # minutes confirmed and uploaded


S = MeetingStatus
# The meeting lifecycle (State pattern as a transition table): every status change goes
# through Meeting.move_to, so an impossible jump can never be written.
TRANSITIONS: dict[MeetingStatus, frozenset[MeetingStatus]] = {
    S.DRAFT: frozenset({S.DRAFT, S.READY}),
    S.READY: frozenset({S.DRAFT, S.READY, S.LIVE}),
    S.LIVE: frozenset({S.PAUSED, S.PROCESSING, S.READY}),  # READY = the live run was abandoned
    S.PAUSED: frozenset({S.LIVE, S.PROCESSING, S.READY}),
    S.PROCESSING: frozenset({S.REVIEW}),
    S.REVIEW: frozenset({S.REVIEW, S.ARCHIVED}),
    S.ARCHIVED: frozenset(),
}
LIVE_STATUSES = frozenset({S.LIVE, S.PAUSED})


class Meeting(BaseModel):
    id: str
    topic: str
    language: Language
    duration_minutes: int
    status: MeetingStatus = S.DRAFT
    planned_points: list[str] = []
    previous_meeting_id: str | None = None
    created_at: str
    started_at: str | None = None
    ended_at: str | None = None
    workspace_id: str | None = None

    def require(self, allowed, action: str) -> None:
        """Raise InvalidStateError unless the meeting is in one of the allowed statuses."""
        if self.status not in allowed:
            raise InvalidStateError(f"Cannot {action} while the meeting is '{self.status}'.")

    def move_to(self, target: MeetingStatus) -> None:
        if target not in TRANSITIONS[self.status]:
            raise InvalidStateError(f"A meeting cannot go from '{self.status}' to '{target}'.")
        self.status = target

    @property
    def is_live(self) -> bool:
        return self.status in LIVE_STATUSES


class PreviousMeetingContext(BaseModel):
    """What a follow-up meeting carries over from the meeting before it."""

    topic: str
    summary: str = ""
    unresolved_issues: list[str] = []
    action_items: list[dict] = []  # {task, assignee, due, status}, only the ones not done

    @property
    def has_items(self) -> bool:
        return bool(self.summary or self.unresolved_issues or self.action_items)
