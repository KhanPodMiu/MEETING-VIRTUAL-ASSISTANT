import json

from ..domain.agenda import AgendaItem
from ..domain.extraction import Extraction
from ..domain.transcript import Segment, render_lines
from ..ports import LLMClient
from .language import date_context, language_name
from .prompts import extraction as prompt

# Lines before the first new one, shown again so a sentence split by VAD keeps its context.
CONTEXT_LINES = 3


class ItemExtractor:
    """Asks for the decisions, tasks, deadlines and open issues in the new sentences.

    Runs incrementally and sees what was already captured, so it reports new items or updates
    instead of listing everything again. ExtractionLedger verifies and merges the answer.
    """

    def __init__(self, llm: LLMClient):
        self._llm = llm

    def propose(
        self,
        segments: list[Segment],
        cursor: int,
        captured: list[Extraction],
        meeting_date: str,
        agenda: list[AgendaItem],
        language: str,
    ) -> list[dict]:
        if cursor >= len(segments):
            return []
        parts = [
            prompt.INSTRUCTIONS.format(
                date_context=date_context(meeting_date),
                first_new=segments[cursor].id,
                language=language_name(language),
            )
        ]
        if agenda:
            parts.append("<agenda>\n" + "\n".join(f"- {i.id}: {i.title}" for i in agenda) + "\n</agenda>")
        known = "\n".join(
            f"- {i.id} [{i.type}] {i.content} | assignee: {i.assignee} | deadline: {i.deadline}" for i in captured
        )
        parts.append(f"<captured>\n{known}\n</captured>")
        parts.append(f"<transcript>\n{render_lines(segments[max(0, cursor - CONTEXT_LINES) :])}\n</transcript>")
        return json.loads(self._llm.complete("\n\n".join(parts), schema=prompt.SCHEMA, max_tokens=3000))["items"]
