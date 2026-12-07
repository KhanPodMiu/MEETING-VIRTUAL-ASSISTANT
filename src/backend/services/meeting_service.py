from __future__ import annotations  # a method named `list` would shadow list[...] in annotations on Python 3.13

import uuid

from ..core.clock import now
from ..core.errors import NotFoundError
from ..domain.meeting import Meeting, MeetingStatus
from ..domain.transcript import Segment
from ..infra.storage.repositories import MeetingRepository, WorkspaceRepository
from .session_registry import SessionRegistry


class MeetingService:
    def __init__(self, registry: SessionRegistry, meetings: MeetingRepository, workspaces: WorkspaceRepository):
        self._registry = registry
        self._meetings = meetings
        self._workspaces = workspaces

    def list(self, status: str | None, limit: int) -> list[Meeting]:
        return self._meetings.list(status=status, limit=limit)

    def get(self, meeting_id: str) -> Meeting:
        session = self._registry.get(meeting_id)
        with session:
            return session.meeting.model_copy()

    def transcript(self, meeting_id: str, after: str | None = None) -> list[Segment]:
        """The transcript, or only the segments after the given id (used after a reconnect)."""
        session = self._registry.get(meeting_id)
        with session:
            segments = list(session.transcript)
        if after is None:
            return segments
        ids = [s.id for s in segments]
        if after not in ids:
            raise NotFoundError(f"No segment with id {after}", code="SEGMENT_NOT_FOUND")
        return segments[ids.index(after) + 1 :]

    def create(
        self, topic: str, language: str, duration_minutes: int, planned_points: list[str], previous_meeting_id: str | None
    ) -> Meeting:
        # Checked before the folder is created, so a bad reference leaves no orphan data.
        if previous_meeting_id is not None and not self._meetings.exists(previous_meeting_id):
            raise NotFoundError(f"No previous meeting with id {previous_meeting_id}", code="MEETING_NOT_FOUND")
        meeting = Meeting(
            id=str(uuid.uuid4()),
            topic=topic,
            language=language,
            duration_minutes=duration_minutes,
            planned_points=planned_points,
            previous_meeting_id=previous_meeting_id,
            created_at=now(),
        )
        session = self._registry.create(meeting)
        with session:
            self._meetings.add(meeting)
            if previous_meeting_id is not None:
                session.previous_context = self._meetings.previous_context(previous_meeting_id)
            return meeting.model_copy()

    def assign_workspace(self, meeting_id: str, workspace_id: str | None) -> Meeting:
        """File confirmed minutes under a workspace (None takes them out)."""
        session = self._registry.get(meeting_id)
        with session:
            session.meeting.require({MeetingStatus.ARCHIVED}, "file the minutes in a workspace")
        if workspace_id is not None and not self._workspaces.exists(workspace_id):
            raise NotFoundError(f"No workspace with id {workspace_id}", code="WORKSPACE_NOT_FOUND")
        with session:
            session.meeting.workspace_id = workspace_id
            self._meetings.save(session.meeting)
            return session.meeting.model_copy()
