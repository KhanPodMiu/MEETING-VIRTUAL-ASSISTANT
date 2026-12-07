import json

from ..core.errors import LLMCallError
from ..domain.agenda import AgendaItem
from ..domain.extraction import Extraction
from ..domain.minutes import headings
from ..ports import LLMClient
from .language import date_context, language_name
from .prompts import minutes as prompt


class MinutesWriter:
    """Writes the summary paragraph of the minutes. It sees the reviewed facts so it never
    contradicts them; the facts themselves are copied into the minutes, not rewritten."""

    def __init__(self, llm: LLMClient):
        self._llm = llm

    def summarize(
        self, transcript: str, meeting_date: str, agenda: list[AgendaItem], language: str, extractions: list[Extraction]
    ) -> str:
        if not transcript.strip():
            return headings(language)["no_transcript"]  # no API call for an empty transcript
        parts = []
        if agenda:
            parts.append("<agenda>\n" + "\n".join(f"- {i.title}" for i in agenda) + "\n</agenda>")
        parts.append(f"<facts>\n{_facts(extractions)}\n</facts>")
        parts.append(f"<transcript>\n{transcript}\n</transcript>")
        instructions = prompt.INSTRUCTIONS.format(date_context=date_context(meeting_date), language=language_name(language))
        reply = self._llm.complete(instructions + "\n\n" + "\n\n".join(parts), schema=prompt.SCHEMA, max_tokens=1024)
        try:
            return json.loads(reply)["summary"]
        except (ValueError, KeyError, TypeError) as exc:
            raise LLMCallError.bad_output("Minutes summary returned an unexpected structure.") from exc


def _facts(extractions: list[Extraction]) -> str:
    lines = []
    for item in extractions:
        details = []
        if item.type in ("action_item", "deadline"):
            details = [f"{f}: {getattr(item, f) if getattr(item, f) is not None else 'unknown'}" for f in ("assignee", "deadline")]
        lines.append(f"- [{item.type}] {item.content}" + (f" ({', '.join(details)})" if details else ""))
    return "\n".join(lines) or "(none)"
