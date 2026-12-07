from fastapi import APIRouter

from ...domain.meeting import Meeting
from ...domain.minutes import Minutes
from ..deps import ContainerDep
from ..schemas import MinutesEdit

router = APIRouter(prefix="/meetings/{meeting_id}/minutes", tags=["minutes"])


@router.get("", response_model=Minutes)
def read_minutes(meeting_id: str, c: ContainerDep):
    return c.minutes.get(meeting_id)


@router.post("/generate", response_model=Minutes)
def generate_minutes(meeting_id: str, c: ContainerDep):
    return c.minutes.generate(meeting_id)


@router.put("", response_model=Minutes)
def update_minutes(meeting_id: str, body: MinutesEdit, c: ContainerDep):
    return c.minutes.update(meeting_id, body.markdown)


@router.post("/confirm", response_model=Meeting)
def confirm_minutes(meeting_id: str, c: ContainerDep):
    return c.minutes.confirm(meeting_id)
