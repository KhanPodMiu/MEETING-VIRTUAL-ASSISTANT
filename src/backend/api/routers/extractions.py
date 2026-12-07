from fastapi import APIRouter

from ...domain.extraction import Conflict
from ..deps import ContainerDep
from ..schemas import ConflictList, ConflictResolve, ExtractionList

router = APIRouter(prefix="/meetings/{meeting_id}", tags=["extractions"])


@router.get("/extractions", response_model=ExtractionList)
def read_extractions(meeting_id: str, c: ContainerDep, type: str | None = None):
    """`type`: optional, comma-separated decision | action_item | deadline | unresolved_issue."""
    return ExtractionList(items=c.extractions.list(meeting_id, type))


@router.get("/conflicts", response_model=ConflictList)
def read_conflicts(meeting_id: str, c: ContainerDep):
    return ConflictList(items=c.extractions.conflicts(meeting_id))


@router.post("/conflicts/{conflict_id}/resolve", response_model=Conflict)
def resolve_conflict(meeting_id: str, conflict_id: str, body: ConflictResolve, c: ContainerDep):
    return c.extractions.resolve(meeting_id, conflict_id, body.chosen_value)
