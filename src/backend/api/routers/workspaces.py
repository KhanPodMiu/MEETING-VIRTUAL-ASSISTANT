from fastapi import APIRouter

from ...domain.workspace import Workspace
from ..deps import ContainerDep
from ..schemas import WorkspaceEdit, WorkspaceList, WorkspaceNew

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


@router.get("", response_model=WorkspaceList)
def list_workspaces(c: ContainerDep):
    return WorkspaceList(items=c.workspaces.list())


@router.post("", status_code=201, response_model=Workspace)
def create_workspace(body: WorkspaceNew, c: ContainerDep):
    return c.workspaces.create(body.name, body.icon, body.color)


@router.patch("/{workspace_id}", response_model=Workspace)
def update_workspace(workspace_id: str, body: WorkspaceEdit, c: ContainerDep):
    return c.workspaces.update(workspace_id, body.name, body.icon, body.color)


@router.delete("/{workspace_id}", response_model=WorkspaceList)
def delete_workspace(workspace_id: str, c: ContainerDep):
    return WorkspaceList(items=c.workspaces.delete(workspace_id))
