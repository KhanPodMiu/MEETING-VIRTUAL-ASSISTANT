import re

from pydantic import BaseModel

# Accepted upload types and the mime_type label stored for them.
MIME_TYPES = {".md": "markdown", ".txt": "text", ".pdf": "pdf", ".docx": "docx"}
MAX_FILE_BYTES = 10 * 1024 * 1024  # 10 MB

_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


class Document(BaseModel):
    """An uploaded file, as the API shows it."""

    id: str
    meeting_id: str
    filename: str
    mime_type: str
    size_bytes: int
    uploaded_at: str


class StoredDocument(Document):
    """An uploaded file with its text, which the agenda generator reads."""

    text: str
    headings: list[str] = []


def file_extension(filename: str) -> str:
    return filename[filename.rfind(".") :].lower() if "." in filename else ""


def markdown_headings(text: str) -> list[str]:
    """'# Plan\\n## Demo recorder\\n...' -> ['Plan', 'Demo recorder']. Skips lines inside ``` code blocks."""
    headings = []
    in_code = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_code = not in_code
            continue
        match = _HEADING.match(line)
        if match and not in_code:
            headings.append(match.group(2))
    return headings
