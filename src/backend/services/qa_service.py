from ..ai.meeting_assistant import Answer, MeetingAssistant
from ..core.errors import BadRequestError
from ..domain.meeting import LIVE_STATUSES
from .session_registry import SessionRegistry


class QAService:
    def __init__(self, registry: SessionRegistry, assistant: MeetingAssistant):
        self._registry = registry
        self._assistant = assistant

    def ask(self, meeting_id: str, question: str) -> Answer:
        question = question.strip()
        if not question:
            raise BadRequestError("The question is empty.")
        session = self._registry.get(meeting_id)
        with session:
            session.meeting.require(LIVE_STATUSES, "ask a question")
            meeting = session.meeting.model_copy()
            agenda = [item.model_copy() for item in session.agenda]
            segments = list(session.transcript)
            history = list(session.qa_history)
        answer = self._assistant.answer(meeting, agenda, segments, history, question)  # LLM, outside the lock
        with session:
            session.remember_answer(question, answer.answer)
        return answer
