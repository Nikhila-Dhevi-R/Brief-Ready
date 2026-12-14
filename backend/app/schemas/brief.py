"""
Pydantic schemas for Project Brief and Deliverables Checklist generation (Steps 7 & 8).
"""

from typing import List, Optional

from pydantic import BaseModel, Field

from app.schemas.clarifications import ClarificationAnswerRecord
from app.schemas.requirements import RequirementRecord, UserMode


class BriefSection(BaseModel):
    """One editable section of the structured project brief."""

    id: str
    title: str
    content: str


class DeliverablesChecklistItem(BaseModel):
    """One editable checklist item derived from the project brief."""

    id: str
    title: str
    category: str = "Deliverable"
    completed: bool = False
    status_note: str = "Confirmed"


class GenerateBriefRequest(BaseModel):
    """Payload for POST /api/brief/generate."""

    original_request: str = Field(..., min_length=1, max_length=5000)
    mode: UserMode
    requirements: List[RequirementRecord]
    clarification_history: List[ClarificationAnswerRecord] = Field(default_factory=list)
    model_id: Optional[str] = None


class RawBriefSection(BaseModel):
    """Unvalidated brief section returned by Gemini."""

    title: str
    content: str


class RawChecklistItem(BaseModel):
    """Unvalidated checklist item returned by Gemini."""

    title: str
    category: str = "Deliverable"
    status_note: str = "To be confirmed"


class RawBriefOutput(BaseModel):
    """Structured JSON schema expected from Gemini brief generation."""

    project_title: str = "Untitled Project Brief"
    sections: List[RawBriefSection] = Field(default_factory=list)
    checklist: List[RawChecklistItem] = Field(default_factory=list)


class GenerateBriefResponse(BaseModel):
    """Validated, structured project brief and deliverables checklist."""

    project_title: str
    mode: UserMode
    sections: List[BriefSection]
    checklist: List[DeliverablesChecklistItem]
    clarification_questions_list: List[str] = Field(default_factory=list)
    human_review_notice: str
    model_used: Optional[str] = None
    provider_used: Optional[str] = None

