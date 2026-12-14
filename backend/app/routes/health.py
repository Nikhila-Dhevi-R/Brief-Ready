"""
Health and connectivity routes.

Used in Phase 1 (and as a runtime readiness check) to confirm the React
frontend can communicate with the FastAPI backend.
"""

from fastapi import APIRouter, Depends

from app.config import Settings, get_settings
from app.schemas.health import HealthResponse, MvpLimits
from app.database import open_database
from pathlib import Path

router = APIRouter(tags=["Health"])

DB_PATH = Path(__file__).resolve().parents[2] / 'briefready_auth.sqlite3'


@router.get("/health", response_model=HealthResponse)
def health_check(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Return service status without exposing any sensitive configuration."""
    database_backend = "postgresql" if settings.database_url.strip() else "sqlite"
    db_path = DB_PATH if database_backend == "sqlite" else settings.database_url

    # Validate database connectivity
    try:
        with open_database(db_path) as db:
            db.execute("SELECT 1")
    except Exception:
        database_status = "unreachable"
    else:
        database_status = "reachable"

    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        gemini_configured=settings.is_gemini_configured,
        openai_configured=settings.is_openai_configured,
        any_ai_configured=settings.is_gemini_configured or settings.is_openai_configured,
        database_backend=database_backend,
        database_status=database_status,
        database_ready=database_status == "reachable",
        message="BriefReady backend is running and reachable.",
        limits=MvpLimits(
            daily_analysis_limit=settings.daily_analysis_limit,
            max_request_chars=settings.max_request_chars,
            max_clarification_rounds=settings.max_clarification_rounds,
        ),
    )

