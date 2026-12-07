"""OpenAI-compatible chat-completions providers (Template Method: subclasses only add their payload fields)."""

import os

import requests

from ...core.errors import LLMCallError

REQUEST_TIMEOUT = (3, 20)


def _retry_after(response) -> float | None:
    """Seconds from the Retry-After header of a 429 response, or None."""
    try:
        return max(0.0, float(response.headers.get("retry-after")))
    except (AttributeError, TypeError, ValueError):
        return None


class ChatCompletionsProvider:
    name: str
    url: str
    key_env: str

    def __init__(self, model: str):
        self.model = model

    def _extra_payload(self, max_tokens: int, schema: dict | None) -> dict:
        raise NotImplementedError

    def request(self, prompt: str, max_tokens: int, temperature: float, schema: dict | None) -> str:
        # Read at call time: keys saved in Settings replace os.environ values while the server runs.
        api_key = os.getenv(self.key_env, "").strip()
        if not api_key:
            raise LLMCallError.unavailable(f"{self.key_env} is missing.")

        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature,
            **self._extra_payload(max_tokens, schema),
        }
        if schema is not None:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "llm_output", "strict": True, "schema": schema},
            }

        try:
            response = requests.post(
                self.url, headers={"Authorization": f"Bearer {api_key}"}, json=payload, timeout=REQUEST_TIMEOUT
            )
        except requests.RequestException as error:
            raise LLMCallError.unavailable(type(error).__name__) from error

        if not response.ok:
            raise LLMCallError.unavailable(
                f"Provider returned HTTP {response.status_code}.",
                _retry_after(response) if response.status_code == 429 else None,
            )

        try:
            choice = response.json()["choices"][0]
            text = choice["message"]["content"]
            finish_reason = choice.get("finish_reason")
        except (ValueError, KeyError, IndexError, TypeError, AttributeError) as error:
            raise LLMCallError.bad_output("Unexpected response format.") from error

        if finish_reason == "length":
            raise LLMCallError.bad_output("Response reached the token limit.")
        if not isinstance(text, str) or not text.strip():
            raise LLMCallError.bad_output("Model returned no text.")
        return text

    def __str__(self) -> str:
        return f"{self.name}/{self.model}"


class GroqProvider(ChatCompletionsProvider):
    name = "groq"
    url = "https://api.groq.com/openai/v1/chat/completions"
    key_env = "GROQ_API_KEY"

    def _extra_payload(self, max_tokens: int, schema: dict | None) -> dict:
        return {"max_completion_tokens": max_tokens, "reasoning_effort": "low"}


class OpenRouterProvider(ChatCompletionsProvider):
    name = "openrouter"
    url = "https://openrouter.ai/api/v1/chat/completions"
    key_env = "OPENROUTER_API_KEY"
    # Reasoning models count their thinking against max_tokens: with the caller's budget alone,
    # long minutes stopped at the limit. The fallback gets this many times the budget.
    TOKEN_FACTOR = 4

    def _extra_payload(self, max_tokens: int, schema: dict | None) -> dict:
        extra = {"max_tokens": max_tokens * self.TOKEN_FACTOR}
        if schema is not None:
            # Only route to endpoints that support the requested schema format.
            extra["provider"] = {"require_parameters": True}
        return extra
