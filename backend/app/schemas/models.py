"""Pydantic schemas for the central AI model registry and model comparison."""

from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from app.schemas.clarifications import ClarificationQuestion
from app.schemas.requirements import AnalyzeResponse, UserMode


class ModelPricing(BaseModel):
    """Configured per-1M-token pricing metadata (never fabricated at runtime)."""

    input_per_1m_usd: Optional[float] = None
    output_per_1m_usd: Optional[float] = None
    currency: str = "USD"
    available: bool = False
    source: Literal["configured_metadata", "unavailable"] = "unavailable"


class ModelConfiguration(BaseModel):
    """Non-secret configuration details for a registered model."""

    supports_json_mode: bool = True
    is_env_default: bool = False
    credential_env_var: str


class ModelInfo(BaseModel):
    """Public metadata for a single configured and available AI model."""

    id: str
    provider: str
    provider_name: str
    model_identifier: str
    display_name: str
    available: bool
    tier: Literal["Economical", "Balanced", "Advanced"]
    description: str
    speed_tier: Literal["Fast", "Moderate", "Deliberate"]
    capability_summary: str
    pricing: ModelPricing
    configuration: ModelConfiguration


class ProviderStatus(BaseModel):
    """Availability status of an AI provider (boolean only, never keys)."""

    id: str
    name: str
    configured: bool
    available_model_count: int


class ModelsCatalogResponse(BaseModel):
    """Response for GET /api/models exposing only configured and available models."""

    providers: List[ProviderStatus]
    models: List[ModelInfo]
    default_model_id: Optional[str] = None


class CompareModelsRequest(BaseModel):
    """Input payload for POST /api/compare."""

    client_request: str = Field(..., description="Raw client request to benchmark.")
    mode: UserMode = Field(default=UserMode.FREELANCER)
    model_ids: List[str] = Field(..., min_length=2, max_length=4)
    include_clarifications: bool = Field(default=True)

    @field_validator("client_request")
    @classmethod
    def validate_client_request(cls, value: str) -> str:
        """Preserve request verbatim while enforcing non-empty and 5,000 char limit."""
        if not value or not value.strip():
            raise ValueError("Client request cannot be empty.")
        if len(value) > 5000:
            raise ValueError(
                f"Client request exceeds the 5,000 character limit ({len(value)} characters)."
            )
        return value

    @field_validator("model_ids")
    @classmethod
    def validate_distinct_models(cls, value: List[str]) -> List[str]:
        """Deduplicate model IDs while preserving order and requiring at least two."""
        seen = set()
        cleaned: List[str] = []
        for item in value:
            norm = (item or "").strip()
            if norm and norm not in seen:
                seen.add(norm)
                cleaned.append(norm)
        if len(cleaned) < 2:
            raise ValueError("Select at least two distinct AI models to compare.")
        return cleaned


class ModelBenchmarkMetrics(BaseModel):
    """Measured latency plus provider-reported usage and rate-derived cost estimate."""

    analysis_latency_ms: Optional[int] = None
    clarification_latency_ms: Optional[int] = None
    total_latency_ms: Optional[int] = None
    latency_source: Literal["measured", "unavailable"] = "unavailable"
    usage_available: bool = False
    usage_source: Literal["provider_reported", "unavailable"] = "unavailable"
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    cost_available: bool = False
    cost_source: Literal["estimated_from_usage_and_rates", "unavailable"] = "unavailable"
    estimated_cost_usd: Optional[float] = None
    pricing: Optional[ModelPricing] = None


class ValidationOutcomeSummary(BaseModel):
    """Summary of EvidenceValidator outcomes for a benchmarked model."""

    confirmed_count: int = 0
    unclear_count: int = 0
    missing_count: int = 0
    total_count: int = 0
    score_percent: int = 0
    downgraded_count: int = 0
    warnings: List[str] = Field(default_factory=list)


class ClarificationBenchmarkResult(BaseModel):
    """Clarification round-1 benchmark output for a model."""

    status: Literal["success", "skipped", "error"] = "skipped"
    question_count: int = 0
    high_priority_count: int = 0
    options_provided_count: int = 0
    questions: List[ClarificationQuestion] = Field(default_factory=list)
    error: Optional[str] = None


class ModelComparisonEntry(BaseModel):
    """Per-model benchmark result including partial failure details."""

    model_id: str
    provider: str
    provider_name: str
    display_name: str
    tier: str
    status: Literal["success", "error"]
    error: Optional[str] = None
    error_code: Optional[int] = None
    metrics: ModelBenchmarkMetrics
    analysis: Optional[AnalyzeResponse] = None
    validation_outcome: Optional[ValidationOutcomeSummary] = None
    clarifications: Optional[ClarificationBenchmarkResult] = None


class TopicClassificationComparison(BaseModel):
    """Shows how models classified the same requirement topic differently."""

    topic: str
    statuses_by_model: dict[str, str]
    differs: bool


class ComparisonSummary(BaseModel):
    """Cross-model deterministic summary highlighting speed, cost, and diffs."""

    succeeded_count: int
    failed_count: int
    fastest_model_id: Optional[str] = None
    lowest_cost_model_id: Optional[str] = None
    classification_differences: List[TopicClassificationComparison] = Field(
        default_factory=list
    )


class CompareModelsResponse(BaseModel):
    """Full comparison response returned by POST /api/compare."""

    original_request: str
    mode: UserMode
    results: List[ModelComparisonEntry]
    summary: ComparisonSummary
