"""
Gemini API client wrapper using httpx.

Sends structured JSON prompts to Google's Gemini REST API and handles:
- Missing or placeholder API keys
- HTTP rate limits (429) and authentication errors (401/403)
- Network timeouts and connection errors
- Empty outputs, blocked responses, and malformed JSON
"""

import json
import re
from typing import Any, Dict, Optional

import httpx

from app.config import Settings, get_settings


class GeminiError(Exception):
    """Base exception for Gemini integration errors."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class GeminiConfigurationError(GeminiError):
    """Raised when GEMINI_API_KEY is missing or still set to the placeholder."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=503)


class GeminiRateLimitError(GeminiError):
    """Raised when the Gemini API returns HTTP 429 rate limit exceeded."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=429)


class GeminiResponseError(GeminiError):
    """Raised when Gemini returns an empty, blocked, or invalid JSON response."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=502)


class GeminiClient:
    """Lightweight HTTP client for calling the Gemini generateContent API."""

    BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
    FALLBACK_MODEL = "gemini-3.5-flash-lite"

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()

    def generate_json(
        self,
        system_instruction: str,
        user_prompt: str,
        temperature: float = 0.1,
    ) -> Dict[str, Any]:
        """
        Send a prompt to Gemini and return the parsed JSON dictionary.

        Raises typed GeminiError subclasses so API routes can return clear,
        user-friendly HTTP errors without leaking internals or secrets.
        """
        if not self.settings.is_gemini_configured:
            raise GeminiConfigurationError(
                "Gemini API key is not configured. Copy backend/.env.example to "
                "backend/.env and set a valid GEMINI_API_KEY."
            )

        payload = {
            "systemInstruction": {
                "parts": [{"text": system_instruction}],
            },
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": user_prompt}],
                }
            ],
            "generationConfig": {
                "temperature": temperature,
                "responseMimeType": "application/json",
            },
        }
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self.settings.gemini_api_key.strip(),
        }

        models_to_try = [self.settings.gemini_model.strip() or self.FALLBACK_MODEL]
        if self.FALLBACK_MODEL not in models_to_try:
            models_to_try.append(self.FALLBACK_MODEL)

        response: Optional[httpx.Response] = None
        for idx, model_name in enumerate(models_to_try):
            url = f"{self.BASE_URL}/{model_name}:generateContent"
            try:
                with httpx.Client(
                    timeout=self.settings.gemini_timeout_seconds
                ) as client:
                    response = client.post(url, json=payload, headers=headers)
            except httpx.TimeoutException as exc:
                raise GeminiError(
                    "The AI service timed out while processing your request. Please try again.",
                    status_code=504,
                ) from exc
            except httpx.RequestError as exc:
                raise GeminiError(
                    "Unable to connect to the Gemini API. Check your network connection and try again.",
                    status_code=502,
                ) from exc

            # Retry once with FALLBACK_MODEL if configured model is retired/unavailable (404)
            if response.status_code == 404 and idx < len(models_to_try) - 1:
                continue
            break

        assert response is not None

        if response.status_code == 429:
            raise GeminiRateLimitError(
                "Gemini API rate limit reached. Please wait a moment and try again."
            )

        if response.status_code in (401, 403):
            raise GeminiError(
                "Gemini API authentication failed. Please verify your GEMINI_API_KEY in backend/.env.",
                status_code=502,
            )

        if response.status_code >= 400:
            detail = self._extract_error_detail(response)
            raise GeminiError(
                f"Gemini API request failed (HTTP {response.status_code}): {detail}",
                status_code=502,
            )

        return self._parse_gemini_response(response.json())

    @staticmethod
    def _extract_error_detail(response: httpx.Response) -> str:
        """Safely pull an error message from a Gemini error payload."""
        try:
            data = response.json()
            return data.get("error", {}).get("message", "Unknown API error")
        except ValueError:
            return response.text[:200] or "Unknown API error"

    @classmethod
    def _parse_gemini_response(cls, body: Dict[str, Any]) -> Dict[str, Any]:
        """Extract text from Gemini candidates and parse it into a JSON object."""
        candidates = body.get("candidates") or []
        if not candidates:
            block_reason = body.get("promptFeedback", {}).get("blockReason")
            if block_reason:
                raise GeminiResponseError(
                    f"The AI request was blocked ({block_reason}). Please rephrase the input."
                )
            raise GeminiResponseError(
                "Gemini returned an empty response with no candidates. Please try again."
            )

        first = candidates[0]
        parts = first.get("content", {}).get("parts") or []
        raw_text = "".join(part.get("text", "") for part in parts).strip()

        if not raw_text:
            finish_reason = first.get("finishReason", "UNKNOWN")
            raise GeminiResponseError(
                f"Gemini returned empty content (finishReason: {finish_reason})."
            )

        cleaned = cls._strip_markdown_fences(raw_text)
        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            raise GeminiResponseError(
                "Gemini returned malformed JSON that could not be parsed."
            ) from exc

        if not isinstance(parsed, dict):
            raise GeminiResponseError(
                "Expected a JSON object from Gemini, but received another JSON type."
            )

        return parsed

    @staticmethod
    def _strip_markdown_fences(text: str) -> str:
        """Remove accidental ```json ... ``` wrappers if present."""
        fenced = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, flags=re.DOTALL)
        if fenced:
            return fenced.group(1).strip()
        return text
