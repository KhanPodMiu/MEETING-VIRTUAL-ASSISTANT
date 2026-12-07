import json

from ..domain.agenda import AgendaItem
from ..domain.transcript import Segment, render_lines
from ..ports import LLMClient
from .prompts import tracker as prompt

# Already-checked lines shown again, so a sentence split by VAD keeps its context.
CONTEXT_LINES = 3


class AgendaTracker:
    """Asks which agenda items the new sentences moved. The answer is only a proposal:
    AgendaStateMachine checks the evidence before anything changes."""

    def __init__(self, llm: LLMClient):
        self._llm = llm

    def propose(self, agenda: list[AgendaItem], segments: list[Segment], cursor: int) -> list[dict]:
        """Transitions shown by segments[cursor:]; cursor = how many segments earlier checks covered."""
        if not agenda or cursor >= len(segments):
            return []
        items = "\n".join(f"- {i.id} [{i.state}] {i.title}" for i in agenda)
        window = segments[max(0, cursor - CONTEXT_LINES) :]
        text = (
            f"{prompt.INSTRUCTIONS.format(first_new=segments[cursor].id)}\n"
            f"<agenda>\n{items}\n</agenda>\n\n"
            f"<transcript>\n{render_lines(window)}\n</transcript>"
        )
        return json.loads(self._llm.complete(text, schema=prompt.SCHEMA, max_tokens=2048))["transitions"]
