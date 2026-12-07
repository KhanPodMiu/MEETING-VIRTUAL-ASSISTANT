"""Every expected failure is an AppError; one handler turns it into the API error envelope."""


class AppError(Exception):
    status = 500
    code = "INTERNAL_ERROR"

    def __init__(self, message: str, *, code: str | None = None, status: int | None = None):
        super().__init__(message)
        if code is not None:
            self.code = code
        if status is not None:
            self.status = status

    @property
    def message(self) -> str:
        return str(self)


class BadRequestError(AppError):
    status = 400
    code = "VALIDATION_ERROR"


class NotFoundError(AppError):
    status = 404
    code = "NOT_FOUND"


class InvalidStateError(AppError):
    status = 409
    code = "INVALID_MEETING_STATE"


class ConflictError(AppError):
    status = 409
    code = "CONFLICT"


class UnprocessableError(AppError):
    status = 422
    code = "UNPROCESSABLE"


class UpstreamError(AppError):
    status = 502
    code = "UPSTREAM_FAILED"


class LLMCallError(AppError):
    """A provider failure (503 LLM_UNAVAILABLE) or an unusable answer (422 LLM_BAD_OUTPUT)."""

    def __init__(self, status: int, code: str, message: str, retry_after: float | None = None):
        super().__init__(message, code=code, status=status)
        self.retry_after = retry_after

    @classmethod
    def unavailable(cls, message: str, retry_after: float | None = None) -> "LLMCallError":
        return cls(503, "LLM_UNAVAILABLE", message, retry_after)

    @classmethod
    def bad_output(cls, message: str) -> "LLMCallError":
        return cls(422, "LLM_BAD_OUTPUT", message)
