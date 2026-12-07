from ..core.clock import now
from ..core.errors import AppError
from ..domain.document import MAX_FILE_BYTES, MIME_TYPES, Document, StoredDocument, file_extension, markdown_headings
from ..infra.documents.markitdown_converter import ConversionError
from ..infra.storage.repositories import MeetingRepository
from ..ports import DocumentConverter
from .session_registry import SessionRegistry


class UnsupportedFileError(AppError):
    status = 415
    code = "UNSUPPORTED_FILE_TYPE"


class DocumentService:
    def __init__(self, registry: SessionRegistry, meetings: MeetingRepository, converter: DocumentConverter):
        self._registry = registry
        self._meetings = meetings
        self._converter = converter

    def upload(self, meeting_id: str, filename: str, content: bytes) -> Document:
        session = self._registry.get(meeting_id)
        extension = file_extension(filename)
        if extension not in MIME_TYPES:
            raise UnsupportedFileError(f"Only .md, .txt, .pdf and .docx are accepted, got {filename!r}")
        if len(content) > MAX_FILE_BYTES:
            raise AppError(f"{filename} is larger than 10 MB", code="FILE_TOO_LARGE", status=413)

        text, headings = self._read(filename, content, extension)
        with session:
            document = StoredDocument(
                id=f"doc_{len(session.documents) + 1:03d}",
                meeting_id=session.id,
                filename=filename,
                mime_type=MIME_TYPES[extension],
                size_bytes=len(content),
                uploaded_at=now(),
                text=text,
                headings=headings,
            )
            self._meetings.add_document(document)
            session.documents.append(document)
        return Document.model_validate(document.model_dump(include=set(Document.model_fields)))

    def _read(self, filename: str, content: bytes, extension: str) -> tuple[str, list[str]]:
        if extension in self._converter.supported_extensions:
            try:
                text = self._converter.to_markdown(content, extension)
            except ConversionError as exc:
                raise UnsupportedFileError(f"Could not read {filename!r}: {exc}") from exc
            return text, markdown_headings(text)
        # utf-8-sig also removes the BOM some Windows editors add.
        text = content.decode("utf-8-sig", errors="replace")
        return text, markdown_headings(text) if extension == ".md" else []
