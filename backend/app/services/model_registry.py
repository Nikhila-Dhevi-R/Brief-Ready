"""
Centrally maintained AI model registry.

Stores provider, model identifier, display name, availability status,
capability description, input/output pricing metadata, and non-secret config details.
Only exposes models whose provider credentials are configured on the backend.
"""

from dataclasses import dataclass
from typing import Dict, List, Literal, Optional

from app.config import Settings, get_settings
from app.schemas.models import (
    ModelConfiguration,
    ModelInfo,
    ModelPricing,
    ModelsCatalogResponse,
    ProviderStatus,
)

PROVIDER_DISPLAY_NAMES = {
    "gemini": "Google Gemini",
    "openai": "OpenAI",
}

PROVIDER_ENV_VARS = {
    "gemini": "GEMINI_API_KEY",
    "openai": "OPENAI_API_KEY",
}

# Normalize older config, saved preferences, and requests from already-open tabs.
# Gemini 2.5 Flash-Lite requires prior usage; new API users receive a 404.
# https://ai.google.dev/gemini-api/docs/deprecations
GEMINI_MODEL_REPLACEMENTS = {
    "gemini-2.5-flash-lite": "gemini-3.5-flash-lite",
    "gemini-2.5-flash": "gemini-3.5-flash-lite",
    "gemini-2.5-pro": "gemini-3.8-flash",
}


def _current_gemini_model(model_name: str) -> str:
    name = model_name.strip()
    return GEMINI_MODEL_REPLACEMENTS.get(name, name)


@dataclass(frozen=True)
class RegisteredModelSpec:
    """Internal definition of a supported model in the central registry."""

    id: str
    provider: str
    model_identifier: str
    display_name: str
    tier: Literal["Economical", "Balanced", "Advanced"]
    description: str
    speed_tier: Literal["Fast", "Moderate", "Deliberate"]
    capability_summary: str
    input_per_1m_usd: Optional[float]
    output_per_1m_usd: Optional[float]
    supports_json_mode: bool = True


# Central catalog of supported models and configured metadata.
# Standard text rates: https://ai.google.dev/gemini-api/docs/pricing (2026-12-13).
# Date-dependent promotional rates and custom model pricing are left unavailable.
BASE_MODEL_CATALOG: List[RegisteredModelSpec] = [
    RegisteredModelSpec(
        id="gemini:gemini-3.5-flash-lite",
        provider="gemini",
        model_identifier="gemini-3.5-flash-lite",
        display_name="Gemini 3.5 Flash-Lite",
        tier="Economical",
        description="Economical: suitable for routine requirement analysis.",
        speed_tier="Fast",
        capability_summary="Low-latency extraction and structured JSON responses for straightforward requests.",
        input_per_1m_usd=0.30,
        output_per_1m_usd=2.50,
    ),
    RegisteredModelSpec(
        id="gemini:gemini-3.6-flash",
        provider="gemini",
        model_identifier="gemini-3.6-flash",
        display_name="Gemini 3.6 Flash",
        tier="Balanced",
        description="Balanced: suitable for everyday project workflows.",
        speed_tier="Fast",
        capability_summary="Balanced reasoning for multi-part scope extraction, clarifications, and briefs.",
        input_per_1m_usd=None,
        output_per_1m_usd=None,
    ),
    RegisteredModelSpec(
        id="gemini:gemini-3.8-flash",
        provider="gemini",
        model_identifier="gemini-3.8-flash",
        display_name="Gemini 3.8 Flash",
        tier="Advanced",
        description="Advanced: suitable for more complex analysis.",
        speed_tier="Moderate",
        capability_summary="Deeper reasoning for dense technical specs, edge cases, and detailed briefs.",
        input_per_1m_usd=None,
        output_per_1m_usd=None,
    ),
    RegisteredModelSpec(
        id="openai:gpt-4o-mini",
        provider="openai",
        model_identifier="gpt-4o-mini",
        display_name="GPT-4o Mini",
        tier="Economical",
        description="Economical: suitable for routine requirement analysis.",
        speed_tier="Fast",
        capability_summary="Cost-efficient structured JSON extraction and quick clarification rounds.",
        input_per_1m_usd=0.15,
        output_per_1m_usd=0.60,
    ),
    RegisteredModelSpec(
        id="openai:gpt-4.1-mini",
        provider="openai",
        model_identifier="gpt-4.1-mini",
        display_name="GPT-4.1 Mini",
        tier="Balanced",
        description="Balanced: suitable for everyday project workflows.",
        speed_tier="Fast",
        capability_summary="Strong instruction following for consistent requirement analysis and brief writing.",
        input_per_1m_usd=0.40,
        output_per_1m_usd=1.60,
    ),
    RegisteredModelSpec(
        id="openai:gpt-4o",
        provider="openai",
        model_identifier="gpt-4o",
        display_name="GPT-4o",
        tier="Advanced",
        description="Advanced: suitable for more complex analysis.",
        speed_tier="Moderate",
        capability_summary="High-capability reasoning for nuanced ambiguity detection and multi-constraint briefs.",
        input_per_1m_usd=2.50,
        output_per_1m_usd=10.00,
    ),
]


class ModelRegistry:
    """Resolves configured models, metadata, and availability from backend settings."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()

    def is_provider_configured(self, provider: str) -> bool:
        """Return whether the backend has a non-placeholder credential for `provider`."""
        if provider == "gemini":
            return self.settings.is_gemini_configured
        if provider == "openai":
            return self.settings.is_openai_configured
        return False

    def _build_catalog_specs(self) -> List[RegisteredModelSpec]:
        """Return central catalog plus any custom env-configured default model IDs."""
        specs: List[RegisteredModelSpec] = list(BASE_MODEL_CATALOG)
        known_ids = {spec.id for spec in specs}

        env_gemini = _current_gemini_model(self.settings.gemini_model or "")
        if env_gemini:
            canonical = f"gemini:{env_gemini}"
            if canonical not in known_ids:
                specs.insert(
                    0,
                    RegisteredModelSpec(
                        id=canonical,
                        provider="gemini",
                        model_identifier=env_gemini,
                        display_name=f"Gemini ({env_gemini})",
                        tier="Economical",
                        description="Economical: suitable for routine requirement analysis.",
                        speed_tier="Fast",
                        capability_summary="Configured via GEMINI_MODEL environment setting.",
                        input_per_1m_usd=None,
                        output_per_1m_usd=None,
                    ),
                )
                known_ids.add(canonical)

        env_openai = (self.settings.openai_model or "").strip()
        if env_openai:
            canonical = f"openai:{env_openai}"
            if canonical not in known_ids:
                specs.append(
                    RegisteredModelSpec(
                        id=canonical,
                        provider="openai",
                        model_identifier=env_openai,
                        display_name=f"OpenAI ({env_openai})",
                        tier="Balanced",
                        description="Balanced: suitable for everyday project workflows.",
                        speed_tier="Fast",
                        capability_summary="Configured via OPENAI_MODEL environment setting.",
                        input_per_1m_usd=None,
                        output_per_1m_usd=None,
                    ),
                )
        return specs

    def _to_model_info(self, spec: RegisteredModelSpec) -> ModelInfo:
        available = self.is_provider_configured(spec.provider)
        pricing_available = (
            spec.input_per_1m_usd is not None and spec.output_per_1m_usd is not None
        )
        is_env_default = (
            (spec.provider == "gemini" and spec.model_identifier == _current_gemini_model(self.settings.gemini_model))
            or (spec.provider == "openai" and spec.model_identifier == self.settings.openai_model.strip())
        )
        return ModelInfo(
            id=spec.id,
            provider=spec.provider,
            provider_name=PROVIDER_DISPLAY_NAMES.get(spec.provider, spec.provider.title()),
            model_identifier=spec.model_identifier,
            display_name=spec.display_name,
            available=available,
            tier=spec.tier,
            description=spec.description,
            speed_tier=spec.speed_tier,
            capability_summary=spec.capability_summary,
            pricing=ModelPricing(
                input_per_1m_usd=spec.input_per_1m_usd,
                output_per_1m_usd=spec.output_per_1m_usd,
                currency="USD",
                available=pricing_available,
                source="configured_metadata" if pricing_available else "unavailable",
            ),
            configuration=ModelConfiguration(
                supports_json_mode=spec.supports_json_mode,
                is_env_default=is_env_default,
                credential_env_var=PROVIDER_ENV_VARS.get(spec.provider, ""),
            ),
        )

    def list_available_models(self) -> List[ModelInfo]:
        """Return only models whose provider is currently configured and available."""
        return [
            self._to_model_info(spec)
            for spec in self._build_catalog_specs()
            if self.is_provider_configured(spec.provider)
        ]

    def get_default_model_id(self) -> Optional[str]:
        """Resolve the default available model ID from configuration."""
        available = self.list_available_models()
        if not available:
            return None

        by_id = {m.id: m for m in available}
        explicit_default = self.get_model(self.settings.default_ai_model or "")
        if explicit_default and explicit_default.id in by_id:
            return explicit_default.id

        # Prefer configured GEMINI_MODEL if Gemini is configured
        gemini_default = f"gemini:{_current_gemini_model(self.settings.gemini_model)}"
        if gemini_default in by_id:
            return gemini_default

        # Otherwise prefer configured OPENAI_MODEL if OpenAI is configured
        openai_default = f"openai:{self.settings.openai_model.strip()}"
        if openai_default in by_id:
            return openai_default

        return available[0].id

    def get_catalog_response(self) -> ModelsCatalogResponse:
        """Build the public catalog payload exposing only configured models."""
        available_models = self.list_available_models()
        counts: Dict[str, int] = {"gemini": 0, "openai": 0}
        for model in available_models:
            counts[model.provider] = counts.get(model.provider, 0) + 1

        providers = [
            ProviderStatus(
                id=pid,
                name=PROVIDER_DISPLAY_NAMES[pid],
                configured=self.is_provider_configured(pid),
                available_model_count=counts.get(pid, 0),
            )
            for pid in ("gemini", "openai")
        ]

        return ModelsCatalogResponse(
            providers=providers,
            models=available_models,
            default_model_id=self.get_default_model_id(),
        )

    def get_model(self, model_id: str) -> Optional[ModelInfo]:
        """Resolve a canonical or bare ID, including older saved Gemini selections."""
        target = (model_id or "").strip()
        if not target:
            return None
        replacement = GEMINI_MODEL_REPLACEMENTS.get(target.removeprefix("gemini:"))
        if replacement:
            target = f"gemini:{replacement}"
        for spec in self._build_catalog_specs():
            if spec.id == target or spec.model_identifier == target:
                return self._to_model_info(spec)
        return None

    def resolve_model(self, model_id: Optional[str] = None) -> Optional[ModelInfo]:
        """Resolve an optional requested model ID, falling back to default."""
        if model_id and model_id.strip():
            return self.get_model(model_id)
        default_id = self.get_default_model_id()
        if default_id:
            return self.get_model(default_id)
        return None
