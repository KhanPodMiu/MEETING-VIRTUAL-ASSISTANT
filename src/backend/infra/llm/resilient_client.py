import json
import logging
from time import sleep

from jsonschema import Draft202012Validator, ValidationError

from ...core.errors import LLMCallError
from .providers import ChatCompletionsProvider

LOGGER = logging.getLogger(__name__)

RETRY_DELAY_SECONDS = 0.5
# On HTTP 429 the retry waits for the provider's Retry-After (at most this long), so a short
# rate-limit pause does not send the request to the weaker fallback model.
MAX_RATE_LIMIT_WAIT_SECONDS = 20


class ResilientLLMClient:
    """LLMClient that tries providers in order (Chain of Responsibility) and validates JSON locally.

    The default chain is the primary model twice, then the fallback model once.
    """

    def __init__(self, attempts: list[ChatCompletionsProvider], sleep=sleep):
        if not attempts:
            raise ValueError("At least one provider is needed.")
        self._attempts = attempts
        self._sleep = sleep

    def complete(self, prompt: str, *, schema: dict | None = None, max_tokens: int = 512, temperature: float = 0.0) -> str:
        if not prompt.strip():
            raise ValueError("The prompt must not be empty.")
        if max_tokens < 1:
            raise ValueError("The token limit must be positive.")
        validator = None
        if schema is not None:
            Draft202012Validator.check_schema(schema)
            validator = Draft202012Validator(schema)

        failures: list[str] = []
        failure: LLMCallError | None = None
        for number, provider in enumerate(self._attempts, start=1):
            try:
                text = provider.request(prompt, max_tokens, temperature, schema)
                if validator is not None:
                    # Validated here so every provider follows the same output contract.
                    validator.validate(json.loads(text))
                return text
            except LLMCallError as error:
                failure = error
            except (json.JSONDecodeError, ValidationError):
                failure = LLMCallError.bad_output("Model output does not match the JSON schema.")

            message = f"Attempt {number} ({provider}): {failure.code}: {failure}"
            failures.append(message)
            LOGGER.warning("%s", message)
            if number == 1 and len(self._attempts) > 1:
                wait = RETRY_DELAY_SECONDS
                if failure.retry_after:
                    wait = min(max(wait, failure.retry_after), MAX_RATE_LIMIT_WAIT_SECONDS)
                self._sleep(wait)

        raise LLMCallError(failure.status, failure.code, " | ".join(failures))
