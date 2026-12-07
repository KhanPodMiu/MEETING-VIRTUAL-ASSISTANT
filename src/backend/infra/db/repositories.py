"""Repository pattern: every database query lives here; services only see domain objects."""

from __future__ import annotations  # a method named `list` would shadow list[...] in annotations on Python 3.13

from pathlib import Path

from sqlalchemy import delete, select, update
from sqlalchemy.orm import selectinload, sessionmaker

from ...domain.agenda import AgendaItem
from ...domain.document import StoredDocument
from ...domain.meeting import Meeting, PreviousMeetingContext
from ...domain.minutes import ActionItem, Minutes
from ...domain.session import MeetingSession
from ...domain.transcript import Segment
from ...domain.workspace import Workspace
from .models import (
    ActionItemModel,
    AgendaItemModel,
    DocumentModel,
    MeetingModel,
    MinutesModel,
    TranscriptModel,
    WorkspaceModel,
)

_MEETING_FIELDS = tuple(Meeting.model_fields)
_AGENDA_FIELDS = tuple(AgendaItem.model_fields)
_DOCUMENT_FIELDS = tuple(StoredDocument.model_fields)


def _meeting(row: MeetingModel) -> Meeting:
    return Meeting.model_validate({f: getattr(row, f) for f in _MEETING_FIELDS})


class MeetingRepository:
    def __init__(self, session_factory: sessionmaker):
        self._db = session_factory

    # ---- meetings ----

    def exists(self, meeting_id: str) -> bool:
        with self._db() as db:
            return db.scalar(select(MeetingModel.id).where(MeetingModel.id == meeting_id)) is not None

    def list(self, status: str | None = None, limit: int = 50) -> list[Meeting]:
        """Newest first, optionally filtered by status."""
        with self._db() as db:
            stmt = select(MeetingModel).order_by(MeetingModel.created_at.desc())
            if status is not None:
                stmt = stmt.where(MeetingModel.status == status)
            return [_meeting(row) for row in db.scalars(stmt.limit(limit)).all()]

    def add(self, meeting: Meeting) -> None:
        with self._db() as db:
            db.add(MeetingModel(**meeting.model_dump()))
            db.commit()

    def save(self, meeting: Meeting) -> None:
        """Write the meeting's mutable fields: status, recording times and workspace."""
        with self._db() as db:
            db.execute(
                update(MeetingModel)
                .where(MeetingModel.id == meeting.id)
                .values(
                    status=meeting.status,
                    started_at=meeting.started_at,
                    ended_at=meeting.ended_at,
                    workspace_id=meeting.workspace_id,
                )
            )
            db.commit()

    def load(self, meeting_id: str, data_dir: Path) -> MeetingSession | None:
        """Rebuild a session from the database (after a restart, or for an archived meeting)."""
        with self._db() as db:
            row = db.scalar(
                select(MeetingModel)
                .where(MeetingModel.id == meeting_id)
                .options(
                    selectinload(MeetingModel.documents),
                    selectinload(MeetingModel.agenda_items),
                    selectinload(MeetingModel.transcript),
                    selectinload(MeetingModel.minutes),
                    selectinload(MeetingModel.action_items),
                )
            )
            if row is None:
                return None
            session = MeetingSession(_meeting(row), data_dir / row.id)
            session.documents = [
                StoredDocument.model_validate({f: getattr(d, f) for f in _DOCUMENT_FIELDS}) for d in row.documents
            ]
            session.agenda = [
                AgendaItem.model_validate({f: getattr(i, f) for f in _AGENDA_FIELDS}) for i in row.agenda_items
            ]
            if row.transcript is not None:
                session.transcript = [Segment.model_validate(s) for s in row.transcript.segments]
                session.transcript_text = row.transcript.full_text
            if row.minutes is not None:
                session.minutes = Minutes(
                    meeting_id=row.id,
                    status=row.minutes.status,
                    summary=row.minutes.summary,
                    decisions=list(row.minutes.decisions),
                    action_items=[
                        ActionItem(task=a.task, assignee=a.assignee, due=a.due, quote=a.quote) for a in row.action_items
                    ],
                    unresolved_issues=list(row.minutes.unresolved_issues),
                    markdown=row.minutes.markdown,
                    updated_at=row.minutes.updated_at,
                )
            return session

    def previous_context(self, meeting_id: str) -> PreviousMeetingContext | None:
        """Summary, open issues and unfinished action items of an earlier meeting."""
        with self._db() as db:
            row = db.scalar(
                select(MeetingModel)
                .where(MeetingModel.id == meeting_id)
                .options(selectinload(MeetingModel.minutes), selectinload(MeetingModel.action_items))
            )
            if row is None:
                return None
            return PreviousMeetingContext(
                topic=row.topic,
                summary=row.minutes.summary if row.minutes else "",
                unresolved_issues=list(row.minutes.unresolved_issues) if row.minutes else [],
                action_items=[
                    {"task": a.task, "assignee": a.assignee, "due": a.due, "status": a.status}
                    for a in row.action_items
                    if a.status != "done"
                ],
            )

    # ---- parts of a meeting ----

    def add_document(self, document: StoredDocument) -> None:
        with self._db() as db:
            db.add(DocumentModel(**document.model_dump()))
            db.commit()

    def replace_agenda(self, meeting: Meeting, items: list[AgendaItem]) -> None:
        """Replace every agenda item and save the meeting status in one transaction."""
        with self._db() as db:
            db.execute(delete(AgendaItemModel).where(AgendaItemModel.meeting_id == meeting.id))
            db.add_all([AgendaItemModel(**item.model_dump()) for item in items])
            db.execute(update(MeetingModel).where(MeetingModel.id == meeting.id).values(status=meeting.status))
            db.commit()

    def save_transcript(self, meeting_id: str, segments: list[Segment], full_text: str, updated_at: str) -> None:
        with self._db() as db:
            db.merge(
                TranscriptModel(
                    meeting_id=meeting_id,
                    segments=[s.model_dump() for s in segments],
                    full_text=full_text,
                    updated_at=updated_at,
                )
            )
            db.commit()

    def save_minutes(self, meeting: Meeting, minutes: Minutes) -> None:
        """Upsert the minutes, replace their action items and save the meeting status."""
        with self._db() as db:
            db.merge(
                MinutesModel(
                    meeting_id=meeting.id,
                    status=minutes.status,
                    summary=minutes.summary,
                    decisions=list(minutes.decisions),
                    unresolved_issues=list(minutes.unresolved_issues),
                    markdown=minutes.markdown,
                    updated_at=minutes.updated_at,
                )
            )
            db.execute(delete(ActionItemModel).where(ActionItemModel.meeting_id == meeting.id))
            db.add_all(
                [
                    ActionItemModel(meeting_id=meeting.id, position=n, task=a.task, assignee=a.assignee, due=a.due, quote=a.quote)
                    for n, a in enumerate(minutes.action_items, start=1)
                ]
            )
            db.execute(update(MeetingModel).where(MeetingModel.id == meeting.id).values(status=meeting.status))
            db.commit()

    def update_minutes_markdown(self, meeting_id: str, markdown: str, updated_at: str) -> None:
        with self._db() as db:
            db.execute(
                update(MinutesModel).where(MinutesModel.meeting_id == meeting_id).values(markdown=markdown, updated_at=updated_at)
            )
            db.commit()

    def confirm_minutes(self, meeting: Meeting, updated_at: str) -> None:
        """Mark the minutes confirmed and save the meeting status in one transaction."""
        with self._db() as db:
            db.execute(
                update(MinutesModel).where(MinutesModel.meeting_id == meeting.id).values(status="confirmed", updated_at=updated_at)
            )
            db.execute(update(MeetingModel).where(MeetingModel.id == meeting.id).values(status=meeting.status))
            db.commit()


class WorkspaceRepository:
    def __init__(self, session_factory: sessionmaker):
        self._db = session_factory

    @staticmethod
    def _workspace(row: WorkspaceModel) -> Workspace:
        return Workspace(id=row.id, name=row.name, icon=row.icon, color=row.color, created_at=row.created_at)

    def list(self) -> list[Workspace]:
        with self._db() as db:
            return [self._workspace(r) for r in db.scalars(select(WorkspaceModel).order_by(WorkspaceModel.created_at)).all()]

    def exists(self, workspace_id: str) -> bool:
        with self._db() as db:
            return db.get(WorkspaceModel, workspace_id) is not None

    def add(self, workspace: Workspace) -> None:
        with self._db() as db:
            db.add(WorkspaceModel(**workspace.model_dump()))
            db.commit()

    def update(self, workspace_id: str, values: dict) -> Workspace | None:
        """Apply the given fields; None if there is no such workspace."""
        with self._db() as db:
            row = db.get(WorkspaceModel, workspace_id)
            if row is None:
                return None
            for field, value in values.items():
                setattr(row, field, value)
            db.commit()
            return self._workspace(row)

    def delete(self, workspace_id: str) -> bool:
        """The meetings stay, they just leave the workspace. False if there is no such workspace."""
        with self._db() as db:
            row = db.get(WorkspaceModel, workspace_id)
            if row is None:
                return False
            # Explicit, not only ON DELETE SET NULL: SQLite does not enforce foreign keys by default.
            db.execute(update(MeetingModel).where(MeetingModel.workspace_id == workspace_id).values(workspace_id=None))
            db.delete(row)
            db.commit()
            return True
