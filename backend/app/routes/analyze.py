"""
Requirement analysis API route (`POST /api/analyze`).

Flow:
Input Validation (Pydantic) -> Gemini Extraction -> Evidence & Status Validation -> JSON Response.
"""

from fastapi import APIRouter, Depends, HTTPException

from app.schemas.requirements import AnalyzeRequest, AnalyzeResponse
from app.services.ai_provider import AIProviderError
from app.services.evidence_validator import EvidenceValidator
from app.services.requirement_extractor import RequirementExtractor
from app.routes.auth import current_user

router = APIRouter(tags=["Analysis"])


def get_requirement_extractor() -> RequirementExtractor:
    """FastAPI dependency returning the requirement extractor service."""
    return RequirementExtractor()


def get_evidence_validator() -> EvidenceValidator:
    """FastAPI dependency returning the evidence validation service."""
    return EvidenceValidator()


@router.post("/analyze", response_model=AnalyzeResponse)
def analyze_client_request(
    payload: AnalyzeRequest,
    user: dict = Depends(current_user),
    extractor: RequirementExtractor = Depends(get_requirement_extractor),
    validator: EvidenceValidator = Depends(get_evidence_validator),
) -> AnalyzeResponse:
    """
    Analyse a raw client project request using Gemini and validate all evidence.

    Never returns raw unchecked LLM output: every Confirmed and Unclear item is
    verified against `payload.client_request`, and Missing items never carry quotes.
    """
    try:
        raw_output, meta = extractor.extract_with_meta(
            client_request=payload.client_request,
            mode=payload.mode,
            model_id=payload.model_id,
        )
    except AIProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    response = validator.validate(
        original_request=payload.client_request,
        mode=payload.mode,
        raw_output=raw_output,
    )
    response.model_used = meta.model_id if meta else payload.model_id
    response.provider_used = meta.provider if meta else None
    return response

