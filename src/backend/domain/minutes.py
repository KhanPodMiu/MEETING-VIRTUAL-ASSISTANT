from typing import Literal

from pydantic import BaseModel

from .extraction import Extraction

# Fixed text of the minutes document, in the meeting language.
HEADINGS = {
    "en": {
        "title": "Meeting Minutes", "date": "Date", "summary": "Summary", "decisions": "Decisions",
        "no_decisions": "No decisions were made.", "actions": "Action Items", "task": "Task",
        "assignee": "Assignee", "deadline": "Deadline", "no_actions": "No action items.",
        "issues": "Unresolved Issues", "meeting_id": "Meeting ID",
        "no_transcript": "No transcript was available.", "missing": "_missing_",
    },
    "vi": {
        "title": "Biên bản cuộc họp", "date": "Ngày", "summary": "Tóm tắt", "decisions": "Quyết định",
        "no_decisions": "Không có quyết định nào.", "actions": "Việc cần làm", "task": "Công việc",
        "assignee": "Người phụ trách", "deadline": "Hạn chót", "no_actions": "Không có việc cần làm.",
        "issues": "Vấn đề chưa giải quyết", "meeting_id": "Mã cuộc họp",
        "no_transcript": "Không có bản ghi lời nói.", "missing": "_chưa có_",
    },
}


def headings(language: str) -> dict[str, str]:
    return HEADINGS.get(language, HEADINGS["en"])


class ActionItem(BaseModel):
    task: str
    assignee: str | None
    due: str | None  # YYYY-MM-DD
    quote: str  # verbatim excerpt from the transcript that supports this item


class Minutes(BaseModel):
    meeting_id: str
    status: Literal["draft", "confirmed"] = "draft"
    summary: str
    decisions: list[str]
    action_items: list[ActionItem]
    unresolved_issues: list[str]
    markdown: str  # the full document the user can read and edit
    updated_at: str

    @classmethod
    def draft(
        cls, *, meeting_id: str, topic: str, meeting_date: str, language: str,
        summary: str, extractions: list[Extraction], updated_at: str,
    ) -> "Minutes":
        """The facts come straight from the reviewed extractions, never from the LLM."""
        def of(*types):
            return [item for item in extractions if item.type in types]

        minutes = cls(
            meeting_id=meeting_id,
            summary=summary,
            decisions=[item.content for item in of("decision")],
            action_items=[
                ActionItem(task=i.content, assignee=i.assignee, due=i.deadline, quote=i.evidence.quote)
                for i in of("action_item", "deadline")
            ],
            unresolved_issues=[item.content for item in of("unresolved_issue")],
            markdown="",
            updated_at=updated_at,
        )
        minutes.markdown = MarkdownRenderer(language).render(minutes, topic, meeting_date)
        return minutes


class MarkdownRenderer:
    """Renders minutes as the Markdown document stored in Minutes.markdown."""

    def __init__(self, language: str):
        self.h = headings(language)

    def render(self, minutes: Minutes, topic: str, meeting_date: str) -> str:
        h = self.h
        lines = [f"# {h['title']} — {topic}", f"**{h['date']}:** {meeting_date}  ", ""]
        lines += [f"## {h['summary']}", "", minutes.summary, ""]

        lines += [f"## {h['decisions']}", ""]
        lines += [f"- {d}" for d in minutes.decisions] or [f"_{h['no_decisions']}_"]
        lines.append("")

        lines += [f"## {h['actions']}", ""]
        if minutes.action_items:
            lines += [f"| {h['task']} | {h['assignee']} | {h['deadline']} |", "|---|---|---|"]
            for item in minutes.action_items:
                # A missing field is shown as missing, never guessed or hidden; pipes are escaped.
                task = item.task.replace("|", "\\|")
                assignee = (item.assignee or h["missing"]).replace("|", "\\|")
                lines.append(f"| {task} | {assignee} | {item.due or h['missing']} |")
        else:
            lines.append(f"_{h['no_actions']}_")
        lines.append("")

        if minutes.unresolved_issues:
            lines += [f"## {h['issues']}", ""]
            lines += [f"- {issue}" for issue in minutes.unresolved_issues]
            lines.append("")

        lines.append(f"---\n_{h['meeting_id']}: {minutes.meeting_id}_")
        return "\n".join(lines)
