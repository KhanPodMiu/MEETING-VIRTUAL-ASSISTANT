from fastapi import APIRouter

from ...services.agenda_service import AgendaProposal
from ..deps import ContainerDep
from ..schemas import AgendaEdit, AgendaList

router = APIRouter(prefix="/meetings/{meeting_id}/agenda", tags=["agenda"])


@router.get("", response_model=AgendaList)
def read_agenda(meeting_id: str, c: ContainerDep):
    return AgendaList(items=c.agenda.get(meeting_id))


@router.post("/generate", response_model=AgendaProposal)
def generate_agenda(meeting_id: str, c: ContainerDep):
    return c.agenda.generate(meeting_id)


@router.put("", response_model=AgendaList)
def confirm_agenda(meeting_id: str, body: AgendaEdit, c: ContainerDep):
    return AgendaList(items=c.agenda.confirm(meeting_id, body.items))
