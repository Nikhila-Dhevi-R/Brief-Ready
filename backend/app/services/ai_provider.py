"""
Common AI provider interface, shared response/usage models, and error types.

Allows BriefReady services to call any configured AI provider adapter
(Google Gemini, OpenAI, or future providers) through one structured JSON contract.
"""

from abc import ABC, abstractmethod
import re
from typing import Any, Dict, Literal, Optional

from pydantic import BaseModel


class AIProviderError(Exception):
    """Base exception for provider-independent AI integration errors."""

    def __init__(
        self, message: str, status_code: int = 502, provider: str = ""
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.provider = provider


class AIConfigurationError(AIProviderError):
    """Raised when a provider credential or model configuration is missing."""

    def __init__(self, message: str, provider: str = "") -> None:
        super().__init__(message, status_code=503, provider=provider)


class AIRateLimitError(AIProviderError):
    """Raised when an upstream provider returns HTTP 429 rate limit exceeded."""

    def __init__(self, message: str, provider: str = "") -> None:
        super().__init__(message, status_code=429, provider=provider)


class AIResponseError(AIProviderError):
    """Raised when a provider returns an empty, blocked, or invalid JSON response."""

    def __init__(self, message: str, provider: str = "") -> None:
        super().__init__(message, status_code=502, provider=provider)


class TokenUsage(BaseModel):
    """Provider-reported token usage. Never fabricated when absent."""

    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    available: bool = False
    source: Literal["provider_reported", "unavailable"] = "unavailable"


class AIProviderResponse(BaseModel):
    """Structured JSON output paired with measured latency and reported token usage."""

    data: Dict[str, Any]
    provider: str
    model_id: str
    latency_ms: int
    usage: TokenUsage = TokenUsage()


def strip_markdown_fences(text: str) -> str:
    """Remove accidental ```json ... ``` wrappers if present."""
    fenced = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, flags=re.DOTALL)
    if fenced:
        return fenced.group(1).strip()
    return text


class BaseAIProvider(ABC):
    """Common interface every AI provider adapter must implement."""

    provider_name: str = ""

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True if this provider has non-placeholder credentials configured."""

    @abstractmethod
    def generate_json_with_meta(
        self,
        system_instruction: str,
        user_prompt: str,
        model_id: str,
        temperature: float = 0.1,
    ) -> AIProviderResponse:
        """Send a structured JSON prompt to `model_id` and return data + metadata."""

    def generate_json(
        self,
        system_instruction: str,
        user_prompt: str,
        temperature: float = 0.1,
        model_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Convenience wrapper returning only the parsed JSON dictionary."""
        if not model_id:
            raise AIConfigurationError(
                f"No model identifier provided for provider '{self.provider_name}'.",
                provider=self.provider_name,
            )
        return self.generate_json_with_meta(
            system_instruction=system_instruction,
            user_prompt=user_prompt,
            model_id=model_id,
            temperature=temperature,
        ).data


def invoke_ai_json(
    ai_client: Any,
    system_instruction: str,
    user_prompt: str,
    temperature: float = 0.1,
    model_id: Optional[str] = None,
) -> tuple[Dict[str, Any], Optional[AIProviderResponse]]:
    """
    Call either a metadata-aware provider/router or a legacy stub with generate_json().

    Returns (parsed_dict, optional_metadata_response).
    """
    if hasattr(ai_client, "generate_json_with_meta"):
        meta_response = ai_client.generate_json_with_meta(
            system_instruction=system_instruction,
            user_prompt=user_prompt,
            model_id=model_id,
            temperature=temperature,
        )
        return meta_response.data, meta_response

    raw_dict = ai_client.generate_json(
        system_instruction=system_instruction,
        user_prompt=user_prompt,
        temperature=temperature,
    )
    return raw_dict, None
