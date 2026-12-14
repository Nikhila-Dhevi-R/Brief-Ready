"""
OpenAI API client and BaseAIProvider adapter using httpx.

Sends structured JSON-mode chat completion requests to OpenAI and extracts
measured latency and provider-reported token usage when present.
"""

import json
import time
from typing import Any, Dict, Optional

import httpx

from app.config import Settings, get_settings
from app.services.ai_provider import (
    AIConfigurationError,
    AIProviderError,
    AIProviderResponse,
    AIRateLimitError,
    AIResponseError,
    BaseAIProvider,
    TokenUsage,
    strip_markdown_fences,
)


class OpenAIProvider(BaseAIProvider):
    """Lightweight HTTP client & BaseAIProvider adapter for OpenAI Chat Completions."""

    provider_name = "openai"
    CHAT_COMPLETIONS_URL = "https://api.openai.com/v1/chat/completions"

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()

    def is_configured(self) -> bool:
        """Return True if OPENAI_API_KEY is configured."""
        return self.settings.is_openai_configured

    def generate_json_with_meta(
        self,
        system_instruction: str,
        user_prompt: str,
        model_id: str,
        temperature: float = 0.1,
    ) -> AIProviderResponse:
        """Send a JSON-mode prompt to OpenAI and return parsed data + metadata."""
        if not self.settings.is_openai_configured:
            raise AIConfigurationError(
                "OpenAI API key is not configured. Set a valid OPENAI_API_KEY in backend/.env.",
                provider=self.provider_name,
            )

        chosen_model = (model_id or self.settings.openai_model).strip()
        if not chosen_model:
            raise AIConfigurationError(
                "No OpenAI model identifier was specified.",
                provider=self.provider_name,
            )

        payload = {
            "model": chosen_model,
            "messages": [
                {"role": "system", "content": system_instruction},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
            "response_format": {"type": "json_object"},
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.settings.openai_api_key.strip()}",
        }

        started = time.perf_counter()
        try:
            with httpx.Client(timeout=self.settings.openai_timeout_seconds) as client:
                response = client.post(
                    self.CHAT_COMPLETIONS_URL, json=payload, headers=headers
                )
        except httpx.TimeoutException as exc:
            raise AIProviderError(
                "The OpenAI service timed out while processing your request. Please try again.",
                status_code=504,
                provider=self.provider_name,
            ) from exc
        except httpx.RequestError as exc:
            raise AIProviderError(
                "Unable to connect to the OpenAI API. Check your network connection and try again.",
                status_code=502,
                provider=self.provider_name,
            ) from exc

        latency_ms = max(0, round((time.perf_counter() - started) * 1000))

        if response.status_code == 429:
            raise AIRateLimitError(
                "OpenAI API rate limit reached. Please wait a moment and try again.",
                provider=self.provider_name,
            )

        if response.status_code in (401, 403):
            raise AIProviderError(
                "OpenAI API authentication failed. Please verify your OPENAI_API_KEY in backend/.env.",
                status_code=502,
                provider=self.provider_name,
            )

        if response.status_code >= 400:
            detail = self._extract_error_detail(response)
            raise AIProviderError(
                f"OpenAI API request failed (HTTP {response.status_code}): {detail}",
                status_code=502,
                provider=self.provider_name,
            )

        body = response.json()
        parsed = self._parse_openai_response(body)
        usage = self._extract_usage(body)
        return AIProviderResponse(
            data=parsed,
            provider=self.provider_name,
            model_id=chosen_model,
            latency_ms=latency_ms,
            usage=usage,
        )

    @staticmethod
    def _extract_error_detail(response: httpx.Response) -> str:
        """Safely pull an error message from an OpenAI error payload."""
        try:
            data = response.json()
            return data.get("error", {}).get("message", "Unknown API error")
        except ValueError:
            return response.text[:200] or "Unknown API error"

    @staticmethod
    def _extract_usage(body: Dict[str, Any]) -> TokenUsage:
        """Extract provider-reported token counts from OpenAI usage object if present."""
        usage = body.get("usage")
        if not isinstance(usage, dict):
            return TokenUsage()

        prompt_tokens = usage.get("prompt_tokens")
        completion_tokens = usage.get("completion_tokens")
        total_tokens = usage.get("total_tokens")

        if prompt_tokens is None and completion_tokens is None and total_tokens is None:
            return TokenUsage()

        in_val = int(prompt_tokens) if isinstance(prompt_tokens, (int, float)) else None
        out_val = (
            int(completion_tokens)
            if isinstance(completion_tokens, (int, float))
            else None
        )
        tot_val = (
            int(total_tokens)
            if isinstance(total_tokens, (int, float))
            else (
                (in_val + out_val)
                if in_val is not None and out_val is not None
                else None
            )
        )
        return TokenUsage(
            input_tokens=in_val,
            output_tokens=out_val,
            total_tokens=tot_val,
            available=True,
            source="provider_reported",
        )

    @classmethod
    def _parse_openai_response(cls, body: Dict[str, Any]) -> Dict[str, Any]:
        """Extract message content from OpenAI choices and parse it into a JSON object."""
        choices = body.get("choices") or []
        if not choices:
            raise AIResponseError(
                "OpenAI returned an empty response with no choices. Please try again.",
                provider=cls.provider_name,
            )

        first = choices[0]
        finish_reason = first.get("finish_reason")
        if finish_reason == "content_filter":
            raise AIResponseError(
                "The OpenAI request was filtered due to safety policies. Please rephrase the input.",
                provider=cls.provider_name,
            )

        content = (first.get("message") or {}).get("content") or ""
        raw_text = content.strip() if isinstance(content, str) else ""
        if not raw_text:
            raise AIResponseError(
                f"OpenAI returned empty content (finish_reason: {finish_reason or 'UNKNOWN'}).",
                provider=cls.provider_name,
            )

        cleaned = strip_markdown_fences(raw_text)
        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            raise AIResponseError(
                "OpenAI returned malformed JSON that could not be parsed.",
                provider=cls.provider_name,
            ) from exc

        if not isinstance(parsed, dict):
            raise AIResponseError(
                "Expected a JSON object from OpenAI, but received another JSON type.",
                provider=cls.provider_name,
            )

        return parsed
