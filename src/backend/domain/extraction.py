"""Decisions, action items, deadlines and unresolved issues pulled out of the transcript.

The LLM proposes; the ExtractionLedger verifies and merges. Evidence the LLM cannot back up
with a verbatim quote is left empty, and the review flags are computed here, never taken
from the model. Two different stated values for one field open a Conflict: the user
chooses, the backend never does.
"""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from . import evidence as ev
from .evidence import Evidence
from .transcript import Segment, index_by_id

ExtractionType = Literal["decision", "action_item", "deadline", "unresolved_issue"]
TYPES: tuple[str, ...] = ("decision", "action_item", "deadline", "unresolved_issue")
ConflictField = Literal["assignee", "deadline"]
CONFLICT_FIELDS: tuple[ConflictField, ...] = ("assignee", "deadline")

# Fields a type needs; a null one is listed in missing_fields. Decisions and issues have no
# owner or due date by nature, so nothing is "missing" for them.
REQUIRED_FIELDS = {"action_item": ("assignee", "deadline"), "deadline": ("deadline",)}


class Extraction(BaseModel):
    id: str
    meeting_id: str
    type: ExtractionType
    content: str
    assignee: str | None = None
    deadline: str | None = None  # YYYY-MM-DD
    agenda_item_id: str | None = None
    evidence: Evidence = Field(default_factory=Evidence)
    missing_fields: list[str] = []
    is_low_confidence: bool = False  # a cited transcript segment is low confidence
    needs_confirmation: bool = True
    task_id: str | None = None  # Task merge is not built yet


class ConflictOption(BaseModel):
    value: str
    evidence: Evidence


class Conflict(BaseModel):
    id: str
    meeting_id: str
    task_id: str | None = None
    extraction_id: str  # the Extraction whose field got two values
    field: ConflictField
    options: list[ConflictOption]  # one per stated value, each with its evidence
    resolved: bool = False
    chosen_value: str | None = None


# (event type, payload) pairs the live socket sends: extraction.created / extraction.updated / conflict.created
Event = tuple[str, BaseModel]


def _clean_text(value) -> str | None:
    return (value.strip() or None) if isinstance(value, str) else None


def _clean_date(value) -> str | None:
    text = _clean_text(value)
    if text is None:
        return None
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        return None  # a malformed date is treated as unknown, never repaired


class ExtractionLedger:
    """The extractions and conflicts of one meeting, and how far the transcript was covered.

    Not thread-safe by itself: callers hold the meeting session lock.
    """

    def __init__(self, meeting_id: str):
        self.meeting_id = meeting_id
        self.items: list[Extraction] = []
        self.conflicts: list[Conflict] = []
        self.cursor = 0  # how many transcript segments the passes so far covered

    def reset(self) -> None:
        self.items, self.conflicts, self.cursor = [], [], 0

    def open_conflicts(self) -> list[Conflict]:
        return [c for c in self.conflicts if not c.resolved]

    def of_types(self, *types: str) -> list[Extraction]:
        return [item for item in self.items if item.type in types]

    # ---- building ----

    def build(self, raw: dict, segments: list[Segment], agenda_ids: set[str]) -> Extraction | None:
        """One verified Extraction from an LLM item, or None if it is unusable."""
        content = _clean_text(raw.get("content"))
        if raw.get("type") not in TYPES or content is None:
            return None
        item = Extraction(
            id="",
            meeting_id=self.meeting_id,
            type=raw["type"],
            content=content,
            assignee=_clean_text(raw.get("assignee")),
            deadline=_clean_date(raw.get("deadline")),
            agenda_item_id=raw.get("agenda_item_id") if raw.get("agenda_item_id") in agenda_ids else None,
            evidence=ev.verified(raw.get("segment_ids") or [], raw.get("quote") or "", segments),
        )
        self._set_flags(item, index_by_id(segments))
        return item

    def _set_flags(self, item: Extraction, by_id: dict[str, Segment]) -> None:
        """Recompute the review flags from the item's current data (never sticky)."""
        item.missing_fields = [f for f in REQUIRED_FIELDS.get(item.type, ()) if getattr(item, f) is None]
        item.is_low_confidence = ev.is_low_confidence(item.evidence.segment_ids, by_id)
        item.needs_confirmation = bool(
            item.missing_fields
            or item.evidence.is_empty
            or item.is_low_confidence
            or any(c.extraction_id == item.id and not c.resolved for c in self.conflicts)
        )

    # ---- merging ----

    def merge(self, raw_items: list[dict], segments: list[Segment], agenda_ids: set[str], covered: int) -> list[Event]:
        """Merge an LLM answer that covers segments[:covered]. Returns the events to send,
        or [] when another pass already covered these lines."""
        if self.cursor >= covered:
            return []
        by_seg = index_by_id(segments)
        by_ext = {item.id: item for item in self.items}
        events: list[Event] = []

        for raw in raw_items:
            item = self.build(raw, segments, agenda_ids)
            if item is None:
                continue
            target = by_ext.get(raw.get("update_of")) or self._same_task(item)
            if target is None:
                if self._already_captured(item):
                    continue  # the model repeated something already captured
                item.id = f"ext_{len(self.items) + 1:03d}"
                self.items.append(item)
                by_ext[item.id] = item
                events.append(("extraction.created", item.model_copy(deep=True)))
            else:
                events += self._update(target, item, by_seg)

        self.cursor = covered
        return events

    def _update(self, target: Extraction, item: Extraction, by_seg: dict[str, Segment]) -> list[Event]:
        # A captured item only changes on verified evidence, never on a weak signal.
        if item.evidence.is_empty:
            return []
        before = target.model_copy(deep=True)
        events: list[Event] = []
        filled = False
        if item.agenda_item_id is not None and target.agenda_item_id is None:
            target.agenda_item_id = item.agenda_item_id
            filled = True
        for field in CONFLICT_FIELDS:
            value, current = getattr(item, field), getattr(target, field)
            # null in an update means "not said this time", so it never erases a value.
            if value is None or value == current:
                continue
            if current is None:
                setattr(target, field, value)
                filled = True
            elif (conflict := self._record_conflict(target, field, value, item.evidence)) is not None:
                events.append(("conflict.created", conflict.model_copy(deep=True)))
        if filled:
            target.evidence = target.evidence.merged_with(item.evidence)
        self._set_flags(target, by_seg)
        if target != before:
            events.append(("extraction.updated", target.model_copy(deep=True)))
        return events

    def _same_task(self, item: Extraction) -> Extraction | None:
        """The captured action item this new one repeats (same task, same or unknown owner).

        The model sometimes reports a moved deadline as a brand-new item instead of an update.
        Treating it as an update keeps one row per task and lets a different deadline or owner
        open a Conflict instead of a silent duplicate.
        """
        if item.type not in ("action_item", "deadline"):
            return None
        content = ev.normalize(item.content)
        for old in self.of_types("action_item"):
            if ev.normalize(old.content) != content:
                continue
            a, b = item.assignee, old.assignee
            if a is None or b is None or ev.normalize(a) == ev.normalize(b):
                return old
        return None

    def _already_captured(self, item: Extraction) -> bool:
        ids = set(item.evidence.segment_ids)
        content = item.content.casefold()
        for old in self.of_types(item.type):
            if ids and ids <= set(old.evidence.segment_ids):
                return True
            if not ids and old.content.casefold() == content:
                return True
        return False

    def _record_conflict(self, target: Extraction, field: ConflictField, value: str, evidence: Evidence) -> Conflict | None:
        """Open a Conflict for target.field, or add a value to the open one.
        Returns the conflict to send, or None when nothing new was learned."""
        for conflict in self.open_conflicts():
            if conflict.extraction_id == target.id and conflict.field == field:
                if any(option.value == value for option in conflict.options):
                    return None
                conflict.options.append(ConflictOption(value=value, evidence=evidence))
                return conflict
        conflict = Conflict(
            id=f"cfl_{len(self.conflicts) + 1:03d}",
            meeting_id=self.meeting_id,
            task_id=target.task_id,
            extraction_id=target.id,
            field=field,
            options=[
                # shortcut: the old value cites the item's evidence as a whole; per-field evidence
                # is not tracked. Track it per field if reviewers need precision.
                ConflictOption(value=getattr(target, field), evidence=target.evidence),
                ConflictOption(value=value, evidence=evidence),
            ],
        )
        self.conflicts.append(conflict)
        return conflict

    # ---- resolving ----

    def resolve(self, conflict_id: str, chosen_value: str, segments: list[Segment]) -> Conflict:
        """Apply the user's choice. Raises LookupError (no such conflict), RuntimeError
        (already resolved) or ValueError (the value is not one of the options)."""
        conflict = next((c for c in self.conflicts if c.id == conflict_id), None)
        if conflict is None:
            raise LookupError(conflict_id)
        if conflict.resolved:
            raise RuntimeError(conflict_id)
        option = next((o for o in conflict.options if o.value == chosen_value), None)
        if option is None:
            # Only a stated value can be chosen: every option has evidence, a new value has none.
            raise ValueError(chosen_value)

        conflict.resolved = True
        conflict.chosen_value = chosen_value
        item = next(i for i in self.items if i.id == conflict.extraction_id)
        setattr(item, conflict.field, chosen_value)
        item.evidence = item.evidence.merged_with(option.evidence)
        self._set_flags(item, index_by_id(segments))
        return conflict
