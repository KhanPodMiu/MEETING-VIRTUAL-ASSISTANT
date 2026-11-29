"""Call cloud LLMs with retries, fallback, and optional schema validation."""

from __future__ import annotations

import json
import logging
import os
from time import sleep

import requests
from dotenv import load_dotenv
from jsonschema import Draft202012Validator, ValidationError

LOGGER = logging.getLogger(__name__)

PRIMARY_MODEL = "openai/gpt-oss-20b"
FALLBACK_MODEL = "nvidia/nemotron-3.5-super-vl:free"
REQUEST_TIMEOUT = (3, 20)
RETRY_DELAY_SECONDS = 0.5
# The fallback model reasons before it answers, and its reasoning counts against max_tokens:
# with the caller's budget alone, long minutes stopped at the limit ("Response reached the
# token limit"). The fallback gets this many times the budget.
FALLBACK_TOKEN_FACTOR = 4
# On HTTP 429 the second primary attempt waits for the provider's Retry-After (at most this
# long) instead of RETRY_DELAY_SECONDS: a short rate-limit pause should not send the request
# to the weaker fallback model.
MAX_RATE_LIMIT_WAIT_SECONDS = 20

PROVIDER_SETTINGS = {
    "groq": (
        "https://api.groq.com/openai/v1/chat/completions",
        "GROQ_API_KEY",
    ),
    "openrouter": (
        "https://openrouter.ai/api/v1/chat/completions",
        "OPENROUTER_API_KEY",
    ),
}


class LLMCallError(RuntimeError):
    """Report a service failure or an unusable model response."""

    def __init__(
        self, status: int, code: str, message: str, retry_after: float | None = None
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.retry_after = retry_after


def _retry_after(response) -> float | None:
    """Seconds from the Retry-After header of a 429 response, or None."""
    try:
        return max(0.0, float(response.headers.get("retry-after")))
    except (AttributeError, TypeError, ValueError):
        return None


def _request_text(
    provider: str,
    model: str,
    prompt: str,
    max_tokens: int,
    temperature: float,
    schema: dict | None,
) -> str:
    url, key_name = PROVIDER_SETTINGS[provider]
    api_key = os.getenv(key_name, "").strip()
    if not api_key:
        raise LLMCallError(503, "LLM_UNAVAILABLE", f"{key_name} is missing.")

    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": temperature,
    }

    if provider == "groq":
        payload["max_completion_tokens"] = max_tokens
        payload["reasoning_effort"] = "low"
    else:
        payload["max_tokens"] = max_tokens * FALLBACK_TOKEN_FACTOR

    if schema is not None:
        payload["response_format"] = {
            "type": "json_schema",
            "json_schema": {
                "name": "llm_output",
                "strict": True,
                "schema": schema,
            },
        }
        if provider == "openrouter":
            # Only route to endpoints that support the requested schema format.
            payload["provider"] = {"require_parameters": True}

    try:
        response = requests.post(
            url,
            headers={"Authorization": f"Bearer {api_key}"},
            json=payload,
            timeout=REQUEST_TIMEOUT,
        )
    except requests.RequestException as error:
        raise LLMCallError(
            503, "LLM_UNAVAILABLE", type(error).__name__
        ) from error

    if not response.ok:
        raise LLMCallError(
            503,
            "LLM_UNAVAILABLE",
            f"Provider returned HTTP {response.status_code}.",
            _retry_after(response) if response.status_code == 429 else None,
        )

    try:
        choice = response.json()["choices"][0]
        text = choice["message"]["content"]
        finish_reason = choice.get("finish_reason")
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as error:
        raise LLMCallError(
            422, "LLM_BAD_OUTPUT", "Unexpected response format."
        ) from error

    if finish_reason == "length":
        raise LLMCallError(422, "LLM_BAD_OUTPUT", "Response reached the token limit.")
    if not isinstance(text, str) or not text.strip():
        raise LLMCallError(422, "LLM_BAD_OUTPUT", "Model returned no text.")

    return text


def call_llm(
    _prompt: str,
    _provider: str = "groq",
    _model: str = PRIMARY_MODEL,
    _max_tokens: int = 512,
    _temperature: float = 0.0,
    _schema: dict | None = None,
) -> str:
    """Return the first usable response from two primary attempts and one fallback."""
    if (_provider, _model) != ("groq", PRIMARY_MODEL):
        raise ValueError(f"The configured primary model is groq/{PRIMARY_MODEL}.")
    if not _prompt.strip():
        raise ValueError("The prompt must not be empty.")
    if _max_tokens < 1:
        raise ValueError("The token limit must be positive.")

    validator = None
    if _schema is not None:
        Draft202012Validator.check_schema(_schema)
        validator = Draft202012Validator(_schema)

    load_dotenv()
    attempts = (
        (_provider, _model),
        (_provider, _model),
        ("openrouter", FALLBACK_MODEL),
    )
    failures = []

    for attempt_number, (provider, model) in enumerate(attempts, start=1):
        try:
            text = _request_text(
                provider, model, _prompt, _max_tokens, _temperature, _schema
            )
            if validator is not None:
                # Validate locally so both providers follow the same output contract.
                validator.validate(json.loads(text))
        except LLMCallError as error:
            failure = error
        except (json.JSONDecodeError, ValidationError):
            failure = LLMCallError(
                422, "LLM_BAD_OUTPUT", "Model output does not match the JSON schema."
            )
        else:
            return text

        message = (
            f"Attempt {attempt_number} ({provider}, {model}): "
            f"{failure.code}: {failure}"
        )
        failures.append(message)
        LOGGER.warning("%s", message)

        if attempt_number == 1:
            wait = RETRY_DELAY_SECONDS
            if getattr(failure, "retry_after", None):
                wait = min(max(wait, failure.retry_after), MAX_RATE_LIMIT_WAIT_SECONDS)
            sleep(wait)

    raise LLMCallError(failure.status, failure.code, " | ".join(failures))
