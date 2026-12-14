"""
Clarification Assistant API routes (`POST /api/clarifications/generate` and `/apply`).
"""

from fastapi import APIRouter, Depends, HTTPException

from app.schemas.clarifications import (
    ApplyClarificationsRequest,
    ApplyClarificationsResponse,
    GenerateClarificationsRequest,
    GenerateClarificationsResponse,
)
from app.services.ai_provider import AIProviderError
from app.services.clarification_service import ClarificationService
from app.services.prompt_chat import PromptChatService
from app.schemas.requirements import RequirementRecord
from app.routes.auth import current_user
from pydantic import BaseModel, Field
from typing import Literal, Optional

router = APIRouter(prefix="/clarifications", tags=["Clarifications"])


class ChatMessage(BaseModel):
    role: Literal['user', 'assistant']
    content: str = Field(min_length=1, max_length=5000)


class ChatRequest(BaseModel):
    original_request: str = Field(min_length=1, max_length=5000)
    requirements: list[RequirementRecord] = Field(max_length=100)
    history: list[ChatMessage] = Field(default_factory=list, max_length=100)
    message: str = Field(min_length=1, max_length=5000)
    model_id: Optional[str] = None


def get_prompt_chat_service():
    return PromptChatService()


@router.post('/chat')
def chat(payload: ChatRequest, user=Depends(current_user), service=Depends(get_prompt_chat_service)):
    try:
        return service.respond(payload.original_request, payload.requirements, [item.model_dump() for item in payload.history], payload.message, model_id=payload.model_id)
    except AIProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


def get_clarification_service() -> ClarificationService:
    """FastAPI dependency returning the clarification service."""
    return ClarificationService()


@router.post("/generate", response_model=GenerateClarificationsResponse)
def generate_clarification_questions(
    payload: GenerateClarificationsRequest,
    user=Depends(current_user),
    service: ClarificationService = Depends(get_clarification_service),
) -> GenerateClarificationsResponse:
    """Generate prioritised clarification questions (max 3 rounds per project)."""
    try:
        return service.generate_questions(payload)
    except AIProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.post("/apply", response_model=ApplyClarificationsResponse)
def apply_clarification_answers(
    payload: ApplyClarificationsRequest,
    user=Depends(current_user),
    service: ClarificationService = Depends(get_clarification_service),
) -> ApplyClarificationsResponse:
    """Apply user answers, skips, or undecided flags without altering original text."""
    return service.apply_answers(payload)

