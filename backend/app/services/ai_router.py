"""
Provider-independent AI router dispatching to configured provider adapters.

Resolves canonical model IDs via ModelRegistry and delegates JSON generation
to the corresponding BaseAIProvider adapter (Google Gemini, OpenAI, or future adapters).
"""

from typing import Any, Dict, Optional

from app.config import Settings, get_settings
from app.schemas.models import ModelInfo
from app.services.ai_provider import (
    AIConfigurationError,
    AIProviderError,
    AIProviderResponse,
    BaseAIProvider,
)
from app.services.gemini_client import GeminiProvider
from app.services.model_registry import ModelRegistry
from app.services.openai_client import OpenAIProvider


class AIRouter:
    """Routes structured JSON prompts to the appropriate configured AI provider."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        registry: Optional[ModelRegistry] = None,
        providers: Optional[Dict[str, BaseAIProvider]] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.registry = registry or ModelRegistry(settings=self.settings)
        self.providers: Dict[str, BaseAIProvider] = providers or {
            "gemini": GeminiProvider(settings=self.settings),
            "openai": OpenAIProvider(settings=self.settings),
        }

    def register_provider(self, name: str, provider: BaseAIProvider) -> None:
        """Register an additional AI provider adapter dynamically."""
        self.providers[name] = provider

    def resolve_and_validate(self, model_id: Optional[str] = None) -> ModelInfo:
        """Resolve an optional model ID and verify it is configured and available."""
        if model_id and model_id.strip():
            model_info = self.registry.get_model(model_id)
            if not model_info:
                raise AIProviderError(
                    f"Unsupported AI model '{model_id}'. Choose an available model from settings.",
                    status_code=400,
                )
            if not model_info.available:
                raise AIConfigurationError(
                    f"Model '{model_info.display_name}' is not available because "
                    f"{model_info.configuration.credential_env_var} is not configured.",
                    provider=model_info.provider,
                )
            return model_info

        resolved = self.registry.resolve_model(None)
        if not resolved:
            raise AIConfigurationError(
                "No AI provider API key is configured. Set GEMINI_API_KEY or OPENAI_API_KEY in backend/.env."
            )
        return resolved

    def generate_json_with_meta(
        self,
        system_instruction: str,
        user_prompt: str,
        model_id: Optional[str] = None,
        temperature: float = 0.1,
    ) -> AIProviderResponse:
        """Generate structured JSON using the resolved model and return metadata."""
        model_info = self.resolve_and_validate(model_id)
        adapter = self.providers.get(model_info.provider)
        if not adapter:
            raise AIConfigurationError(
                f"No provider adapter registered for '{model_info.provider}'.",
                provider=model_info.provider,
            )
        response = adapter.generate_json_with_meta(
            system_instruction=system_instruction,
            user_prompt=user_prompt,
            model_id=model_info.model_identifier,
            temperature=temperature,
        )
        # Ensure response carries canonical registry model_id alongside provider info
        return AIProviderResponse(
            data=response.data,
            provider=model_info.provider,
            model_id=model_info.id,
            latency_ms=response.latency_ms,
            usage=response.usage,
        )

    def generate_json(
        self,
        system_instruction: str,
        user_prompt: str,
        temperature: float = 0.1,
        model_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Generate structured JSON dictionary via the resolved provider adapter."""
        return self.generate_json_with_meta(
            system_instruction=system_instruction,
            user_prompt=user_prompt,
            model_id=model_id,
            temperature=temperature,
        ).data
