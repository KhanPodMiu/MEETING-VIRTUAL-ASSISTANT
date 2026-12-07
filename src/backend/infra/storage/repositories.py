"""Repository pattern over JSON files: every read and write of saved data lives here; services only see domain
objects.

    <meetings_dir>/<meeting_id>/meeting.json      Meeting
                               documents.json    StoredDocument[]
                               agenda.json       AgendaItem[]
                               transcript.json   { segments, full_text, updated_at }
                               minutes.json      Minutes
    <data_dir>/workspaces.json                    Workspace[]

Each file is written whole to a temporary file, then renamed over the old one, so a crash never leaves half a file.
"""

from __future__ import annotations  # a method named `list` would shadow list[...] in annotations on Python 3.13

import json
import os
import threading
from pathlib import Path

from ...domain.agenda import AgendaItem
from ...domain.document import StoredDocument
from ...domain.meeting import Meeting, PreviousMeetingContext
from ...domain.minutes import Minutes
from ...domain.session import MeetingSession
from ...domain.transcript import Segment
from ...domain.workspace import Workspace

MEETING, DOCUMENTS, AGENDA, TRANSCRIPT, MINUTES = (
    "meeting.json",
    "documents.json",
    "agenda.json",
    "transcript.json",
    "minutes.json",
)


def _read(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporary, path)


def _dump(models) -> list[dict]:
    return [m.model_dump(mode="json") for m in models]


class MeetingRepository:
    def __init__(self, meetings_dir: Path):
        self.meetings_dir = meetings_dir
        # Writes come from request threads and the live run's worker threads; one lock keeps them whole.
        self._lock = threading.RLock()

    def folder(self, meeting_id: str) -> Path:
        return self.meetings_dir / meeting_id

    def _file(self, meeting_id: str, name: str) -> Path:
        return self.folder(meeting_id) / name

    # ---- meetings ----

    def exists(self, meeting_id: str) -> bool:
        return self._file(meeting_id, MEETING).is_file()

    def _all(self) -> list[Meeting]:
        # shortcut: reads every meeting.json on each call; fine for hundreds of meetings, add an index file beyond that.
        found = (_read(path) for path in self.meetings_dir.glob(f"*/{MEETING}"))
        return [Meeting.model_validate(data) for data in found if data is not None]

    def list(self, status: str | None = None, limit: int = 50) -> list[Meeting]:
        """Newest first, optionally filtered by status."""
        meetings = [m for m in self._all() if status is None or m.status == status]
        return sorted(meetings, key=lambda m: m.created_at, reverse=True)[:limit]

    def add(self, meeting: Meeting) -> None:
        self.save(meeting)

    def save(self, meeting: Meeting) -> None:
        with self._lock:
            _write(self._file(meeting.id, MEETING), meeting.model_dump(mode="json"))

    def clear_workspace(self, workspace_id: str) -> None:
        """Take every meeting out of a deleted workspace."""
        with self._lock:
            for meeting in self._all():
                if meeting.workspace_id == workspace_id:
                    self.save(meeting.model_copy(update={"workspace_id": None}))

    def load(self, meeting_id: str) -> MeetingSession | None:
        """Rebuild a session from its files (after a restart, or for an archived meeting)."""
        data = _read(self._file(meeting_id, MEETING))
        if data is None:
            return None
        session = MeetingSession(Meeting.model_validate(data), self.folder(meeting_id))
        session.documents = [StoredDocument.model_validate(d) for d in _read(self._file(meeting_id, DOCUMENTS), [])]
        session.agenda = [AgendaItem.model_validate(i) for i in _read(self._file(meeting_id, AGENDA), [])]
        transcript = _read(self._file(meeting_id, TRANSCRIPT))
        if transcript is not None:
            session.transcript = [Segment.model_validate(s) for s in transcript["segments"]]
            session.transcript_text = transcript["full_text"]
        minutes = _read(self._file(meeting_id, MINUTES))
        if minutes is not None:
            session.minutes = Minutes.model_validate(minutes)
        return session

    def previous_context(self, meeting_id: str) -> PreviousMeetingContext | None:
        """Summary, open issues and action items of an earlier meeting."""
        data = _read(self._file(meeting_id, MEETING))
        if data is None:
            return None
        minutes = _read(self._file(meeting_id, MINUTES))
        minutes = Minutes.model_validate(minutes) if minutes is not None else None
        return PreviousMeetingContext(
            topic=data["topic"],
            summary=minutes.summary if minutes else "",
            unresolved_issues=list(minutes.unresolved_issues) if minutes else [],
            # Nothing marks an action item done yet, so every one is still open.
            action_items=[
                {"task": a.task, "assignee": a.assignee, "due": a.due, "status": "todo"}
                for a in (minutes.action_items if minutes else [])
            ],
        )

    # ---- parts of a meeting ----

    def add_document(self, document: StoredDocument) -> None:
        with self._lock:
            path = self._file(document.meeting_id, DOCUMENTS)
            _write(path, [*_read(path, []), document.model_dump(mode="json")])

    def replace_agenda(self, meeting: Meeting, items: list[AgendaItem]) -> None:
        """Replace every agenda item and save the meeting status."""
        with self._lock:
            _write(self._file(meeting.id, AGENDA), _dump(items))
            self.save(meeting)

    def save_transcript(self, meeting_id: str, segments: list[Segment], full_text: str, updated_at: str) -> None:
        with self._lock:
            _write(
                self._file(meeting_id, TRANSCRIPT),
                {"segments": _dump(segments), "full_text": full_text, "updated_at": updated_at},
            )

    def save_minutes(self, meeting: Meeting, minutes: Minutes) -> None:
        """Write the minutes (with their action items) and save the meeting status."""
        with self._lock:
            _write(self._file(meeting.id, MINUTES), minutes.model_dump(mode="json"))
            self.save(meeting)

    def _update_minutes(self, meeting_id: str, **values) -> None:
        path = self._file(meeting_id, MINUTES)
        _write(path, {**_read(path), **values})

    def update_minutes_markdown(self, meeting_id: str, markdown: str, updated_at: str) -> None:
        with self._lock:
            self._update_minutes(meeting_id, markdown=markdown, updated_at=updated_at)

    def confirm_minutes(self, meeting: Meeting, updated_at: str) -> None:
        """Mark the minutes confirmed and save the meeting status."""
        with self._lock:
            self._update_minutes(meeting.id, status="confirmed", updated_at=updated_at)
            self.save(meeting)


class WorkspaceRepository:
    def __init__(self, path: Path, meetings: MeetingRepository):
        self._path = path
        self._meetings = meetings
        self._lock = threading.RLock()

    def _save(self, workspaces: list[Workspace]) -> None:
        _write(self._path, _dump(workspaces))

    def list(self) -> list[Workspace]:
        workspaces = [Workspace.model_validate(w) for w in _read(self._path, [])]
        return sorted(workspaces, key=lambda w: w.created_at)

    def exists(self, workspace_id: str) -> bool:
        return any(w.id == workspace_id for w in self.list())

    def add(self, workspace: Workspace) -> None:
        with self._lock:
            self._save([*self.list(), workspace])

    def update(self, workspace_id: str, values: dict) -> Workspace | None:
        """Apply the given fields; None if there is no such workspace."""
        with self._lock:
            workspaces = self.list()
            for i, workspace in enumerate(workspaces):
                if workspace.id == workspace_id:
                    workspaces[i] = workspace.model_copy(update=values)
                    self._save(workspaces)
                    return workspaces[i]
            return None

    def delete(self, workspace_id: str) -> bool:
        """The meetings stay, they just leave the workspace. False if there is no such workspace."""
        with self._lock:
            workspaces = self.list()
            remaining = [w for w in workspaces if w.id != workspace_id]
            if len(remaining) == len(workspaces):
                return False
            self._save(remaining)
        self._meetings.clear_workspace(workspace_id)
        return True
