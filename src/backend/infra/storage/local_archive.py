import shutil
from pathlib import Path


class ArchiveError(RuntimeError):
    """Archiving the meeting files failed."""


class LocalArchiveStorage:
    """ArchiveStorage on the local disk: a confirmed meeting's folder is copied to
    <archive_dir>/<meeting_id>. A cloud implementation only needs the same `archive` method."""

    def __init__(self, archive_dir: Path):
        self._archive_dir = archive_dir

    def archive(self, meeting_id: str, directory: Path) -> Path:
        target = self._archive_dir / meeting_id
        if not directory.exists():
            return target
        try:
            shutil.copytree(directory, target, dirs_exist_ok=True)
        except OSError as exc:
            raise ArchiveError(f"Could not archive meeting {meeting_id}: {exc}") from exc
        return target
