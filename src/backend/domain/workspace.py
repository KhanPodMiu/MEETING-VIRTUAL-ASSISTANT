import re

from pydantic import BaseModel

from ..core.errors import BadRequestError

MAX_NAME_LENGTH = 60
# Icon and colour are names the UI draws; the server only checks they are short and plain.
_LABEL = re.compile(r"^[a-z0-9-]{1,32}$")


class Workspace(BaseModel):
    """A group the user files confirmed minutes under."""

    id: str  # wsp_...
    name: str
    icon: str
    color: str
    created_at: str

    @staticmethod
    def check(name: str | None = None, icon: str | None = None, color: str | None = None) -> None:
        """Raise BadRequestError on the first invalid field (None = not given)."""
        if name is not None and not 1 <= len(name) <= MAX_NAME_LENGTH:
            raise BadRequestError(f"The name must be 1 to {MAX_NAME_LENGTH} characters.")
        for field, value in (("icon", icon), ("color", color)):
            if value is not None and not _LABEL.match(value):
                raise BadRequestError(f"The {field} must be 1 to 32 lowercase letters, digits or dashes.")
