import logging
import tempfile
from pathlib import Path

from markitdown import MarkItDown

LOGGER = logging.getLogger(__name__)


class ConversionError(Exception):
    """The file could not be turned into text."""


class MarkItDownConverter:
    """DocumentConverter for binary office formats (.pdf, .docx, .doc) via MarkItDown."""

    supported_extensions = frozenset({".pdf", ".docx", ".doc"})

    def __init__(self) -> None:
        self._markitdown = MarkItDown()

    def to_markdown(self, content: bytes, extension: str) -> str:
        if extension not in self.supported_extensions:
            raise ConversionError(f"Unsupported file type '{extension}'.")
        if not content:
            raise ConversionError("The file is empty.")
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / f"upload{extension}"
            source.write_bytes(content)
            try:
                text = self._markitdown.convert(str(source)).text_content
            except Exception as exc:  # MarkItDown raises many unrelated types
                raise ConversionError(f"MarkItDown failed: {exc}") from exc
        if not text or not text.strip():
            raise ConversionError("The file has no readable text.")
        LOGGER.info("Converted a %s file to %d characters of Markdown", extension, len(text))
        return text
