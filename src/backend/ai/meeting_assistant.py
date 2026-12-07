import json
import re
import unicodedata

from pydantic import BaseModel

from ..domain.agenda import AgendaItem, AgendaState
from ..domain.meeting import Meeting
from ..domain.transcript import Segment
from ..ports import LLMClient
from .language import language_name
from .prompts import qa as prompt

CONTEXT_CHARS = 60_000
AROUND = 2  # lines kept on each side of a keyword hit, so a hit keeps its context

# Answered from the agenda and the transcript times, without an LLM call.
_TIME_QUESTION = re.compile(
    r"còn (bao lâu|bao nhiêu (phút|thời gian)|mấy phút)|thời gian còn|hết giờ|tiến độ (cuộc )?họp"
    r"|time left|how much time|how long (is|do we have) left|remaining time|meeting progress",
    re.IGNORECASE,
)


class Answer(BaseModel):
    intent: str  # time_progress | meeting_information | idea_suggestion
    answer: str
    sources: list[str]  # segment ids; empty = no evidence (the UI shows the flag)
    is_ai_suggestion: bool


def _norm(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def _words(text: str) -> set[str]:
    return set(re.findall(r"\w+", _norm(text)))


def _clock(seconds: float | None) -> str:
    if seconds is None:
        return "--:--"
    minutes, secs = divmod(int(seconds), 60)
    return f"{minutes:02d}:{secs:02d}"


def select_lines(segments: list[Segment], question: str, budget: int = CONTEXT_CHARS) -> list[int]:
    """Indexes of the segments to show the LLM, in transcript order."""
    if sum(len(s.text) for s in segments) <= budget:
        return list(range(len(segments)))
    words = _words(question)
    scores = [len(words & _words(s.text)) for s in segments]
    hits = sorted((i for i, score in enumerate(scores) if score), key=lambda i: (-scores[i], -i))
    # Lines around the best hits first, then the newest lines (also the answer when nothing hits).
    windows = [range(max(0, i - AROUND), min(len(segments), i + AROUND + 1)) for i in hits]
    windows.append(range(len(segments) - 1, -1, -1))
    chosen, used = set(), 0
    for window in windows:
        for j in window:
            if j in chosen:
                continue
            size = len(segments[j].text)
            if used + size > budget:
                return sorted(chosen)
            chosen.add(j)
            used += size
    return sorted(chosen)


class MeetingAssistant:
    """Answers questions during the meeting: time questions by rule, the rest by the LLM."""

    def __init__(self, llm: LLMClient):
        self._llm = llm

    def answer(
        self, meeting: Meeting, agenda: list[AgendaItem], segments: list[Segment], history: list[dict], question: str
    ) -> Answer:
        if _TIME_QUESTION.search(_norm(question)):
            return self._time_answer(meeting, agenda, segments)
        picked = select_lines(segments, question)
        reply = json.loads(
            self._llm.complete(
                self._prompt(meeting, agenda, segments, picked, history, question),
                schema=prompt.SCHEMA,
                max_tokens=1024,
                temperature=0.2,
            )
        )
        # The model may cite a number that was never shown: keep only real lines, once each.
        sources: list[str] = []
        for n in reply["cites"]:
            if 1 <= n <= len(picked) and segments[picked[n - 1]].id not in sources:
                sources.append(segments[picked[n - 1]].id)
        return Answer(
            intent=reply["intent"],
            answer=reply["answer"],
            sources=sources,
            is_ai_suggestion=reply["intent"] == "idea_suggestion",
        )

    @staticmethod
    def _time_answer(meeting: Meeting, agenda: list[AgendaItem], segments: list[Segment]) -> Answer:
        # shortcut: elapsed = end of the last sentence (paused time excluded), so silence after it is
        # not counted; read a backend timer instead once one exists.
        elapsed = int(max((s.end_seconds for s in segments if s.end_seconds is not None), default=0) // 60)
        remaining = max(0, meeting.duration_minutes - elapsed)
        done = sum(item.state == AgendaState.CONCLUDED for item in agenda)
        if meeting.language == "vi":
            text = f"Đã họp khoảng {elapsed} phút, còn {remaining} phút. {done}/{len(agenda)} mục agenda đã kết luận."
        else:
            text = f"About {elapsed} minutes in, {remaining} minutes left. {done} of {len(agenda)} agenda items are concluded."
        return Answer(intent="time_progress", answer=text, sources=[], is_ai_suggestion=False)

    @staticmethod
    def _prompt(
        meeting: Meeting, agenda: list[AgendaItem], segments: list[Segment], picked: list[int], history: list[dict], question: str
    ) -> str:
        lines, previous = [], -1
        for n, i in enumerate(picked, start=1):
            if i != previous + 1:
                lines.append("…")  # lines left out here
            speaker = f"{segments[i].speaker}: " if segments[i].speaker else ""
            lines.append(f"[{n}] {_clock(segments[i].start_seconds)} {speaker}{segments[i].text}")
            previous = i
        items = "\n".join(f"- {item.title} [{item.state}]" for item in agenda) or "(none)"
        turns = "\n".join(f"<asked>{t['question']}</asked>\n<answered>{t['answer']}</answered>" for t in history)
        transcript = "\n".join(lines) or "(nothing said yet)"
        return (
            f"{prompt.INSTRUCTIONS}\n"
            f"<meeting>\nTopic: {meeting.topic or '(none)'}\nMain language: {language_name(meeting.language)}\n</meeting>\n\n"
            f"<agenda>\n{items}\n</agenda>\n\n"
            f"<transcript>\n{transcript}\n</transcript>\n\n"
            f"<history>\n{turns}\n</history>\n\n"
            f"<question>\n{question}\n</question>"
        )
