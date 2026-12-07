from __future__ import annotations  # a method named `list` would shadow list[...] in annotations on Python 3.13

import uuid

from ..core.clock import now
from ..core.errors import NotFoundError
from ..domain.workspace import Workspace
from ..infra.db.repositories import WorkspaceRepository
from .session_registry import SessionRegistry


def _not_found(workspace_id: str) -> NotFoundError:
    return NotFoundError(f"No workspace with id {workspace_id}", code="WORKSPACE_NOT_FOUND")


class WorkspaceService:
    def __init__(self, workspaces: WorkspaceRepository, registry: SessionRegistry):
        self._workspaces = workspaces
        self._registry = registry

    def list(self) -> list[Workspace]:
        return self._workspaces.list()

    def create(self, name: str, icon: str, color: str) -> Workspace:
        name = name.strip()
        Workspace.check(name, icon, color)
        workspace = Workspace(id=f"wsp_{uuid.uuid4().hex[:8]}", name=name, icon=icon, color=color, created_at=now())
        self._workspaces.add(workspace)
        return workspace

    def update(self, workspace_id: str, name: str | None, icon: str | None, color: str | None) -> Workspace:
        name = name.strip() if name is not None else None
        Workspace.check(name, icon, color)
        values = {k: v for k, v in (("name", name), ("icon", icon), ("color", color)) if v is not None}
        workspace = self._workspaces.update(workspace_id, values)
        if workspace is None:
            raise _not_found(workspace_id)
        return workspace

    def delete(self, workspace_id: str) -> list[Workspace]:
        if not self._workspaces.delete(workspace_id):
            raise _not_found(workspace_id)
        # The database cleared the rows; the meetings already in memory follow.
        for session in self._registry.all():
            with session:
                if session.meeting.workspace_id == workspace_id:
                    session.meeting.workspace_id = None
        return self._workspaces.list()
