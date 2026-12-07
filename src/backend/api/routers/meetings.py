from fastapi import APIRouter, Query, UploadFile

from ...ai.meeting_assistant import Answer
from ...domain.document import Document
from ...domain.meeting import Meeting
from ..deps import ContainerDep
from ..schemas import AskRequest, MeetingList, MeetingWorkspace, NewMeeting, TranscriptList

router = APIRouter(prefix="/meetings", tags=["meetings"])


@router.get("", response_model=MeetingList)
def list_meetings(c: ContainerDep, status: str | None = None, limit: int = Query(default=50, ge=1, le=200)):
    return MeetingList(items=c.meetings.list(status, limit))


@router.post("", status_code=201, response_model=Meeting)
def create_meeting(body: NewMeeting, c: ContainerDep):
    return c.meetings.create(body.topic, body.language, body.duration_minutes, body.planned_points, body.previous_meeting_id)


@router.get("/{meeting_id}", response_model=Meeting)
def read_meeting(meeting_id: str, c: ContainerDep):
    return c.meetings.get(meeting_id)


@router.put("/{meeting_id}/workspace", response_model=Meeting)
def set_workspace(meeting_id: str, body: MeetingWorkspace, c: ContainerDep):
    return c.meetings.assign_workspace(meeting_id, body.workspace_id)


@router.post("/{meeting_id}/documents", status_code=201, response_model=Document)
async def upload_document(meeting_id: str, file: UploadFile, c: ContainerDep):
    return c.documents.upload(meeting_id, file.filename or "", await file.read())


@router.get("/{meeting_id}/transcript", response_model=TranscriptList)
def read_transcript(meeting_id: str, c: ContainerDep, after: str | None = None):
    return TranscriptList(segments=c.meetings.transcript(meeting_id, after))


@router.post("/{meeting_id}/ask", response_model=Answer)
def ask(meeting_id: str, body: AskRequest, c: ContainerDep):
    return c.qa.ask(meeting_id, body.question)
