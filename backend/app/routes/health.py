"""
Health and connectivity routes.

Used in Phase 1 (and as a runtime readiness check) to confirm the React
frontend can communicate with the FastAPI backend.
"""

from fastapi import APIRouter, Depends

from app.config import Settings, get_settings
from app.schemas.health import HealthResponse, MvpLimits

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse)
def health_check(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Return service status without exposing any sensitive configuration."""
    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        gemini_configured=settings.is_gemini_configured,
        message="BriefReady backend is running and reachable.",
        limits=MvpLimits(
            daily_analysis_limit=settings.daily_analysis_limit,
            max_request_chars=settings.max_request_chars,
            max_clarification_rounds=settings.max_clarification_rounds,
        ),
    )

