"""Model comparison & benchmarking API route (`POST /api/compare`)."""

from fastapi import APIRouter, Depends

from app.routes.auth import current_user
from app.schemas.models import CompareModelsRequest, CompareModelsResponse
from app.services.comparison_service import ComparisonService

router = APIRouter(tags=["Comparison"])


def get_comparison_service() -> ComparisonService:
    """FastAPI dependency returning the model comparison service."""
    return ComparisonService()


@router.post("/compare", response_model=CompareModelsResponse)
def compare_models(
    payload: CompareModelsRequest,
    user: dict = Depends(current_user),
    service: ComparisonService = Depends(get_comparison_service),
) -> CompareModelsResponse:
    """
    Evaluate the same client request across two or more configured AI models.

    Every model passes through the standard extraction and EvidenceValidator
    pipeline. Individual provider errors are captured per model without blocking
    valid results from other models.
    """
    return service.compare(payload)
