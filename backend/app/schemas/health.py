"""Schema for the health-check endpoint."""

from pydantic import BaseModel


class MvpLimits(BaseModel):
    """Server-configured MVP limits (ready for server-side enforcement in production)."""

    daily_analysis_limit: int
    max_request_chars: int
    max_clarification_rounds: int


class HealthResponse(BaseModel):
    """Structured health status returned to verify frontend-backend connectivity."""

    status: str
    app_name: str
    version: str
    environment: str
    gemini_configured: bool
    message: str
    limits: MvpLimits

