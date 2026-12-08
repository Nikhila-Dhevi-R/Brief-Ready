"""
Project Brief and Deliverables Checklist API route (`POST /api/brief/generate`).
"""

from fastapi import APIRouter, Depends, HTTPException

from app.schemas.brief import GenerateBriefRequest, GenerateBriefResponse
from app.services.brief_generator import BriefGenerator
from app.services.gemini_client import GeminiError
from app.services.prompt_generator import PromptGenerator
from app.schemas.requirements import RequirementRecord
from app.routes.auth import current_user
from pydantic import BaseModel, Field

router = APIRouter(prefix="/brief", tags=["Brief"])


class PromptRequest(BaseModel):
    requirements: list[RequirementRecord] = Field(max_length=100)


def get_prompt_generator():
    return PromptGenerator()


@router.post('/prompt')
def generate_prompt(payload: PromptRequest, user=Depends(current_user), generator=Depends(get_prompt_generator)):
    try:
        return {'prompt': generator.generate(payload.requirements)}
    except GeminiError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


def get_brief_generator() -> BriefGenerator:
    """FastAPI dependency returning the brief generator service."""
    return BriefGenerator()


@router.post("/generate", response_model=GenerateBriefResponse)
def generate_project_brief(
    payload: GenerateBriefRequest,
    generator: BriefGenerator = Depends(get_brief_generator),
) -> GenerateBriefResponse:
    """Generate a validated, editable 10-section brief and deliverables checklist."""
    try:
        return generator.generate(payload)
    except GeminiError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

