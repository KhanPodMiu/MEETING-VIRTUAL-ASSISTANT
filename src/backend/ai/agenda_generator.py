import json

from pydantic import BaseModel, ValidationError

from ..core.errors import LLMCallError
from ..domain.agenda import TopicCandidate
from ..domain.document import StoredDocument
from ..domain.meeting import Meeting, PreviousMeetingContext
from ..ports import LLMClient
from .language import language_name
from .prompts import agenda as prompt


class _Topic(BaseModel):
    title: str
    source: str
    minutes: int | None = None


class AgendaGenerator:
    """Proposes agenda topics from the planned points, the documents and the previous meeting."""

    def __init__(self, llm: LLMClient):
        self._llm = llm

    def generate(
        self, meeting: Meeting, documents: list[StoredDocument], previous: PreviousMeetingContext | None
    ) -> list[TopicCandidate]:
        body = self._body(meeting, documents, previous)
        if not body:
            return []
        instructions = prompt.INSTRUCTIONS.format(
            duration=meeting.duration_minutes,
            topic_instruction=f'The meeting topic is: "{meeting.topic}".' if meeting.topic else "",
            language=language_name(meeting.language),
        )
        reply = self._llm.complete(instructions + "\n\n" + body, schema=prompt.SCHEMA, max_tokens=1536)
        return self._parse(reply, meeting, documents, previous)

    @staticmethod
    def _body(meeting: Meeting, documents: list[StoredDocument], previous: PreviousMeetingContext | None) -> str:
        parts = []
        if meeting.topic:
            parts.append(f"<meeting_topic>\n{meeting.topic}\n</meeting_topic>")
        if meeting.planned_points:
            points = "\n".join(f"- {p}" for p in meeting.planned_points)
            parts.append(f"<planned_points>\n{points}\n</planned_points>")
        for document in documents:
            parts.append(f'<document filename="{document.filename}">\n{document.text}\n</document>')
        if previous is not None and previous.has_items:
            parts.append(_previous_block(previous))
        return "\n\n".join(parts)

    @staticmethod
    def _parse(
        reply: str, meeting: Meeting, documents: list[StoredDocument], previous: PreviousMeetingContext | None
    ) -> list[TopicCandidate]:
        try:
            topics = [_Topic.model_validate(t) for t in json.loads(reply)["items"]]
        except (ValueError, KeyError, TypeError, ValidationError) as exc:
            raise LLMCallError.bad_output(f"The model did not return the expected JSON: {reply[:200]!r}") from exc

        # With a single kind of input every topic must come from it, whatever the model said.
        active = [
            name
            for name, present in (
                ("planned_point", bool(meeting.planned_points)),
                ("document", bool(documents)),
                ("carry_over", previous is not None and previous.has_items),
            )
            if present
        ]
        only_source = active[0] if len(active) == 1 else None
        candidates = [
            TopicCandidate(
                title=t.title.strip(),
                source=only_source or t.source,
                estimated_minutes=max(1, t.minutes) if t.minutes else None,
            )
            for t in topics
            if t.title.strip()
        ]
        # The prompt asks the model to fit the meeting length; if it did not, shrink every time in proportion.
        total = sum(c.estimated_minutes or 0 for c in candidates)
        if total > meeting.duration_minutes:
            for c in candidates:
                if c.estimated_minutes:
                    c.estimated_minutes = max(1, c.estimated_minutes * meeting.duration_minutes // total)
        return candidates


def _previous_block(previous: PreviousMeetingContext) -> str:
    sections = []
    if previous.summary:
        sections.append(f"<summary>\n{previous.summary}\n</summary>")
    if previous.unresolved_issues:
        issues = "\n".join(f"- {issue}" for issue in previous.unresolved_issues)
        sections.append(f"<unresolved_issues>\n{issues}\n</unresolved_issues>")
    if previous.action_items:
        lines = []
        for item in previous.action_items:
            meta = [f"{label}: {item[key]}" for key, label in (("assignee", "assignee"), ("due", "due"), ("status", "status")) if item.get(key)]
            lines.append(f"- {item['task']}" + (f" ({', '.join(meta)})" if meta else ""))
        sections.append("<action_items>\n" + "\n".join(lines) + "\n</action_items>")
    topic = previous.topic.replace('"', "'")
    return f'<previous_meeting topic="{topic}">\n' + "\n".join(sections) + "\n</previous_meeting>"
