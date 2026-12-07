"""Request bodies and list wrappers. Responses reuse the domain models directly."""

from pydantic import BaseModel, Field

from ..domain.agenda import AgendaItem
from ..domain.extraction import Conflict, Extraction
from ..domain.meeting import Language, Meeting
from ..domain.transcript import Segment
from ..domain.workspace import Workspace
from ..services.settings_service import SettingKey


class NewMeeting(BaseModel):
    topic: str
    language: Language
    duration_minutes: int = Field(ge=1, le=480)
    planned_points: list[str] = []
    previous_meeting_id: str | None = None


class AgendaItemEdit(BaseModel):
    id: str | None = None  # None = a row the user added by hand
    title: str
    estimated_minutes: int = Field(ge=1, le=480)
    order: int


class AgendaEdit(BaseModel):
    items: list[AgendaItemEdit]  # the FULL list the user wants, in order


class MinutesEdit(BaseModel):
    markdown: str


class ConflictResolve(BaseModel):
    chosen_value: str  # must be one of the conflict's option values


class AskRequest(BaseModel):
    question: str


class SettingsEdit(BaseModel):
    values: dict[str, str | None]  # a string saves the key, null removes the saved one


class WorkspaceNew(BaseModel):
    name: str
    icon: str = "folder"
    color: str = "violet"


class WorkspaceEdit(BaseModel):
    name: str | None = None
    icon: str | None = None
    color: str | None = None


class MeetingWorkspace(BaseModel):
    workspace_id: str | None  # null takes the meeting out of its workspace


class MeetingList(BaseModel):
    items: list[Meeting]


class AgendaList(BaseModel):
    items: list[AgendaItem]


class TranscriptList(BaseModel):
    segments: list[Segment]


class ExtractionList(BaseModel):
    items: list[Extraction]


class ConflictList(BaseModel):
    items: list[Conflict]


class SettingsView(BaseModel):
    keys: list[SettingKey]


class WorkspaceList(BaseModel):
    items: list[Workspace]


