from fastapi import APIRouter

from ..deps import ContainerDep
from ..schemas import SettingsEdit, SettingsView

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("", response_model=SettingsView)
def read_settings(c: ContainerDep):
    return SettingsView(keys=c.settings.view())


@router.put("", response_model=SettingsView)
def update_settings(body: SettingsEdit, c: ContainerDep):
    return SettingsView(keys=c.settings.update(body.values))
