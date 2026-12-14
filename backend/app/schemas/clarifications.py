"""
Pydantic schemas for the Clarification Assistant (Steps 5 & 6).
"""

from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field

from app.schemas.requirements import (
    CompletenessSummary,
    PriorityLevel,
    RequirementRecord,
    RequirementStatus,
    UserMode,
)


class ClarificationAction(str, Enum):
    """Actions a user can take on any clarification question."""

    ANSWERED = "answered"
    SKIPPED = "skipped"
    UNDECIDED = "undecided"


class ClarificationQuestion(BaseModel):
    """A single prioritised question linked to an Unclear or Missing requirement."""

    id: str
    requirement_id: str
    target_status: RequirementStatus
    question: str
    why_it_matters: str
    suggested_options: List[str] = Field(default_factory=list)
    priority: PriorityLevel = PriorityLevel.MEDIUM


class ClarificationAnswerRecord(BaseModel):
    """Stores a user's response (or skip/undecided) separately from original text."""

    question_id: str
    requirement_id: str
    question: str
    action: ClarificationAction
    answer_text: Optional[str] = None
    round_number: int = Field(default=1, ge=1, le=3)


class RawClarificationQuestion(BaseModel):
    """Unvalidated question returned by Gemini before requirement ID validation."""

    requirement_id: str
    question: str = Field(..., min_length=3)
    why_it_matters: str = Field(default="Helps clarify project scope.")
    suggested_options: List[str] = Field(default_factory=list)
    priority: PriorityLevel = PriorityLevel.MEDIUM


class RawClarificationOutput(BaseModel):
    """Raw JSON wrapper expected from Gemini for clarification generation."""

    questions: List[RawClarificationQuestion] = Field(default_factory=list)


class GenerateClarificationsRequest(BaseModel):
    """Payload for POST /api/clarifications/generate."""

    original_request: str = Field(..., min_length=1, max_length=5000)
    mode: UserMode
    requirements: List[RequirementRecord]
    round_number: int = Field(default=1, ge=1, le=3)
    previous_answers: List[ClarificationAnswerRecord] = Field(default_factory=list)
    model_id: Optional[str] = None


class GenerateClarificationsResponse(BaseModel):
    """Validated clarification questions for the requested round."""

    round_number: int
    max_rounds: int = 3
    questions: List[ClarificationQuestion]
    model_used: Optional[str] = None
    provider_used: Optional[str] = None


class ApplyClarificationsRequest(BaseModel):
    """Payload for POST /api/clarifications/apply."""

    original_request: str = Field(..., min_length=1, max_length=5000)
    mode: UserMode
    requirements: List[RequirementRecord]
    answers: List[ClarificationAnswerRecord]


class ApplyClarificationsResponse(BaseModel):
    """Updated requirements after revalidating user clarifications."""

    original_request: str
    requirements: List[RequirementRecord]
    completeness: CompletenessSummary
    validation_notes: List[str] = Field(default_factory=list)

