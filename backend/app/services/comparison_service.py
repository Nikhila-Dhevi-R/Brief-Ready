"""
Multi-model comparison and benchmarking service (`POST /api/compare`).

Runs the exact same client request and analysis/clarification instructions
through two or more configured AI models, passes every result through
EvidenceValidator, measures latency, extracts provider-reported usage, and
computes cost estimates only when both usage and pricing metadata exist.
"""

from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List, Optional

from app.schemas.clarifications import GenerateClarificationsRequest
from app.schemas.models import (
    ClarificationBenchmarkResult,
    CompareModelsRequest,
    CompareModelsResponse,
    ComparisonSummary,
    ModelBenchmarkMetrics,
    ModelComparisonEntry,
    ModelInfo,
    TopicClassificationComparison,
    ValidationOutcomeSummary,
)
from app.schemas.requirements import RequirementStatus
from app.services.ai_provider import AIProviderError, TokenUsage
from app.services.ai_router import AIRouter
from app.services.clarification_service import ClarificationService
from app.services.evidence_validator import EvidenceValidator
from app.services.model_registry import ModelRegistry
from app.services.requirement_extractor import RequirementExtractor


def _combine_usage(usages: List[Optional[TokenUsage]]) -> TokenUsage:
    """Combine provider-reported usage only when every executed step reported it."""
    if not usages or any(u is None or not u.available for u in usages):
        return TokenUsage()

    in_vals = [u.input_tokens for u in usages if u is not None]
    out_vals = [u.output_tokens for u in usages if u is not None]
    tot_vals = [u.total_tokens for u in usages if u is not None]

    input_total = sum(v for v in in_vals if v is not None) if all(v is not None for v in in_vals) else None
    output_total = sum(v for v in out_vals if v is not None) if all(v is not None for v in out_vals) else None
    grand_total = (
        sum(v for v in tot_vals if v is not None)
        if all(v is not None for v in tot_vals)
        else (
            (input_total + output_total)
            if input_total is not None and output_total is not None
            else None
        )
    )
    return TokenUsage(
        input_tokens=input_total,
        output_tokens=output_total,
        total_tokens=grand_total,
        available=True,
        source="provider_reported",
    )


def _compute_estimated_cost(
    usage: TokenUsage, model_info: ModelInfo
) -> Optional[float]:
    """Compute estimated USD cost only when usage and pricing are both available."""
    if (
        not usage.available
        or usage.input_tokens is None
        or usage.output_tokens is None
        or not model_info.pricing.available
        or model_info.pricing.input_per_1m_usd is None
        or model_info.pricing.output_per_1m_usd is None
    ):
        return None

    cost = (usage.input_tokens / 1_000_000) * model_info.pricing.input_per_1m_usd + (
        usage.output_tokens / 1_000_000
    ) * model_info.pricing.output_per_1m_usd
    return round(cost, 6)


class ComparisonService:
    """Benchmarks multiple configured AI models on the same client request."""

    def __init__(
        self,
        ai_router: Optional[AIRouter] = None,
        registry: Optional[ModelRegistry] = None,
        validator: Optional[EvidenceValidator] = None,
    ) -> None:
        self.ai_router = ai_router or AIRouter()
        self.registry = registry or self.ai_router.registry
        self.validator = validator or EvidenceValidator()

    def compare(self, payload: CompareModelsRequest) -> CompareModelsResponse:
        """Evaluate all requested models and assemble deterministic comparison data."""
        with ThreadPoolExecutor(max_workers=min(len(payload.model_ids), 4)) as pool:
            futures = [
                pool.submit(self._evaluate_single_model, payload, model_id)
                for model_id in payload.model_ids
            ]
            results = [future.result() for future in futures]

        summary = self._build_summary(results)
        return CompareModelsResponse(
            original_request=payload.client_request,
            mode=payload.mode,
            results=results,
            summary=summary,
        )

    def _evaluate_single_model(
        self, payload: CompareModelsRequest, requested_model_id: str
    ) -> ModelComparisonEntry:
        """Run extraction, validation, and optional clarification for one model."""
        model_info = self.registry.get_model(requested_model_id)
        if not model_info:
            return ModelComparisonEntry(
                model_id=requested_model_id,
                provider="unknown",
                provider_name="Unknown Provider",
                display_name=requested_model_id,
                tier="Balanced",
                status="error",
                error=f"Model '{requested_model_id}' is not registered.",
                error_code=400,
                metrics=ModelBenchmarkMetrics(),
            )

        if not model_info.available:
            return ModelComparisonEntry(
                model_id=model_info.id,
                provider=model_info.provider,
                provider_name=model_info.provider_name,
                display_name=model_info.display_name,
                tier=model_info.tier,
                status="error",
                error=(
                    f"{model_info.display_name} is not available because "
                    f"{model_info.configuration.credential_env_var} is not configured."
                ),
                error_code=503,
                metrics=ModelBenchmarkMetrics(pricing=model_info.pricing),
            )

        extractor = RequirementExtractor(gemini_client=self.ai_router)
        try:
            raw_output, analysis_meta = extractor.extract_with_meta(
                client_request=payload.client_request,
                mode=payload.mode,
                model_id=model_info.id,
            )
        except AIProviderError as exc:
            return ModelComparisonEntry(
                model_id=model_info.id,
                provider=model_info.provider,
                provider_name=model_info.provider_name,
                display_name=model_info.display_name,
                tier=model_info.tier,
                status="error",
                error=exc.message,
                error_code=exc.status_code,
                metrics=ModelBenchmarkMetrics(pricing=model_info.pricing),
            )
        except Exception:
            return ModelComparisonEntry(
                model_id=model_info.id,
                provider=model_info.provider,
                provider_name=model_info.provider_name,
                display_name=model_info.display_name,
                tier=model_info.tier,
                status="error",
                error="Unexpected error while analysing request with this model.",
                error_code=500,
                metrics=ModelBenchmarkMetrics(pricing=model_info.pricing),
            )

        analysis = self.validator.validate(
            original_request=payload.client_request,
            mode=payload.mode,
            raw_output=raw_output,
        )
        analysis.model_used = model_info.id
        analysis.provider_used = model_info.provider

        validation_outcome = ValidationOutcomeSummary(
            confirmed_count=analysis.completeness.confirmed_count,
            unclear_count=analysis.completeness.unclear_count,
            missing_count=analysis.completeness.missing_count,
            total_count=analysis.completeness.total_count,
            score_percent=analysis.completeness.score_percent,
            downgraded_count=len(analysis.warnings),
            warnings=analysis.warnings,
        )

        analysis_latency = analysis_meta.latency_ms if analysis_meta else None
        executed_usages: List[Optional[TokenUsage]] = [
            analysis_meta.usage if analysis_meta else None
        ]

        clarification_latency: Optional[int] = None
        clarifications_result = ClarificationBenchmarkResult(status="skipped")

        unresolved = [
            req for req in analysis.requirements if req.status != RequirementStatus.CONFIRMED
        ]
        if payload.include_clarifications and unresolved:
            clarification_service = ClarificationService(gemini_client=self.ai_router)
            try:
                clar_resp, clar_meta = clarification_service.generate_questions_with_meta(
                    GenerateClarificationsRequest(
                        original_request=payload.client_request,
                        mode=payload.mode,
                        requirements=analysis.requirements,
                        round_number=1,
                        previous_answers=[],
                        model_id=model_info.id,
                    )
                )
                clarification_latency = clar_meta.latency_ms if clar_meta else None
                if clar_meta:
                    executed_usages.append(clar_meta.usage)
                clarifications_result = ClarificationBenchmarkResult(
                    status="success",
                    question_count=len(clar_resp.questions),
                    high_priority_count=sum(
                        1 for q in clar_resp.questions if q.priority.value == "high"
                    ),
                    options_provided_count=sum(
                        1 for q in clar_resp.questions if q.suggested_options
                    ),
                    questions=clar_resp.questions,
                )
            except AIProviderError as exc:
                clarifications_result = ClarificationBenchmarkResult(
                    status="error",
                    error=exc.message,
                )
            except Exception:
                clarifications_result = ClarificationBenchmarkResult(
                    status="error",
                    error="Unable to generate clarification questions for this model.",
                )

        combined_usage = _combine_usage(executed_usages)
        estimated_cost = _compute_estimated_cost(combined_usage, model_info)

        total_latency: Optional[int] = None
        if analysis_latency is not None:
            total_latency = analysis_latency + (clarification_latency or 0)

        metrics = ModelBenchmarkMetrics(
            analysis_latency_ms=analysis_latency,
            clarification_latency_ms=clarification_latency,
            total_latency_ms=total_latency,
            latency_source="measured" if total_latency is not None else "unavailable",
            usage_available=combined_usage.available,
            usage_source=combined_usage.source,
            input_tokens=combined_usage.input_tokens,
            output_tokens=combined_usage.output_tokens,
            total_tokens=combined_usage.total_tokens,
            cost_available=estimated_cost is not None,
            cost_source=(
                "estimated_from_usage_and_rates"
                if estimated_cost is not None
                else "unavailable"
            ),
            estimated_cost_usd=estimated_cost,
            pricing=model_info.pricing,
        )

        return ModelComparisonEntry(
            model_id=model_info.id,
            provider=model_info.provider,
            provider_name=model_info.provider_name,
            display_name=model_info.display_name,
            tier=model_info.tier,
            status="success",
            metrics=metrics,
            analysis=analysis,
            validation_outcome=validation_outcome,
            clarifications=clarifications_result,
        )

    @staticmethod
    def _build_summary(results: List[ModelComparisonEntry]) -> ComparisonSummary:
        """Build cross-model latency, cost, and classification difference summary."""
        succeeded = [r for r in results if r.status == "success"]
        failed = [r for r in results if r.status == "error"]

        with_latency = [
            r for r in succeeded if r.metrics.total_latency_ms is not None
        ]
        fastest_model_id = (
            min(with_latency, key=lambda r: r.metrics.total_latency_ms or 0).model_id
            if with_latency
            else None
        )

        with_cost = [
            r
            for r in succeeded
            if r.metrics.cost_available and r.metrics.estimated_cost_usd is not None
        ]
        lowest_cost_model_id = (
            min(with_cost, key=lambda r: r.metrics.estimated_cost_usd or 0.0).model_id
            if len(with_cost) >= 2
            else None
        )

        topic_labels: Dict[str, str] = {}
        topic_statuses: Dict[str, Dict[str, str]] = {}

        for entry in succeeded:
            if not entry.analysis:
                continue
            for req in entry.analysis.requirements:
                norm = " ".join(req.requirement.strip().lower().split())
                if not norm:
                    continue
                topic_labels.setdefault(norm, req.requirement.strip())
                topic_statuses.setdefault(norm, {})[entry.model_id] = req.status.value

        succeeded_ids = [r.model_id for r in succeeded]
        diffs: List[TopicClassificationComparison] = []
        if len(succeeded_ids) >= 2:
            for norm, label in topic_labels.items():
                status_map: Dict[str, str] = {}
                for mid in succeeded_ids:
                    status_map[mid] = topic_statuses[norm].get(mid, "Not identified")
                unique_statuses = set(status_map.values())
                diffs.append(
                    TopicClassificationComparison(
                        topic=label,
                        statuses_by_model=status_map,
                        differs=len(unique_statuses) > 1,
                    )
                )
            diffs.sort(key=lambda item: (not item.differs, item.topic.lower()))

        return ComparisonSummary(
            succeeded_count=len(succeeded),
            failed_count=len(failed),
            fastest_model_id=fastest_model_id,
            lowest_cost_model_id=lowest_cost_model_id,
            classification_differences=diffs,
        )
