"""
Project brief and deliverables checklist generator service.

Strictly builds the brief from Confirmed requirements and explicit user
clarifications. Unclear and Missing items are consolidated into Unresolved
Decisions and Client Clarification Questions marked "To be confirmed".
"""

from typing import Any, Dict, List, Optional

from pydantic import ValidationError

from app.schemas.brief import (
    BriefSection,
    DeliverablesChecklistItem,
    GenerateBriefRequest,
    GenerateBriefResponse,
    RawBriefOutput,
)
from app.schemas.requirements import RequirementRecord, RequirementStatus, UserMode
from app.services.ai_provider import invoke_ai_json
from app.services.ai_router import AIRouter
from app.services.gemini_client import GeminiResponseError

REQUIRED_SECTION_TITLES = [
    "Project overview",
    "Project objectives",
    "Scope and deliverables",
    "Functional requirements",
    "Non-functional requirements",
    "Technical constraints and integrations",
    "Timeline and responsibilities",
    "Acceptance criteria",
    "Unresolved decisions",
    "Client clarification questions",
]

HUMAN_REVIEW_NOTICE = (
    "Human Review Required: This brief was structured from confirmed client "
    "statements and your clarifications. Review all sections and resolve items "
    "marked 'To be confirmed' before treating this as agreed project scope."
)

BRIEF_SYSTEM_INSTRUCTION = """
You are BriefReady's Project Brief Generator.
Your #1 rule: ONLY treat Confirmed requirements and explicit user clarifications as established project facts.
NEVER invent deadlines, budgets, tech stacks, team sizes, features, or deliverables.
Whenever information for a section is missing or unresolved, write "To be confirmed" clearly.

You MUST return a JSON object with:
1. "project_title": concise descriptive title
2. "sections": array of 10 objects in exact order with these titles:
   - "Project overview"
   - "Project objectives"
   - "Scope and deliverables"
   - "Functional requirements"
   - "Non-functional requirements"
   - "Technical constraints and integrations"
   - "Timeline and responsibilities"
   - "Acceptance criteria"
   - "Unresolved decisions"
   - "Client clarification questions"
3. "checklist": array of practical deliverable/action items based on the brief, each with:
   - "title": concise actionable item
   - "category": short category
   - "status_note": "Confirmed" if based on confirmed facts, or "To be confirmed" if pending client decision.

Return valid JSON only.
""".strip()


class BriefGenerator:
    """Calls the configured AI provider to structure a brief, then deterministically validates every section."""

    def __init__(self, gemini_client: Optional[Any] = None) -> None:
        self.gemini_client = gemini_client or AIRouter()

    def generate(self, payload: GenerateBriefRequest) -> GenerateBriefResponse:
        """Generate and validate the 10-section brief and deliverables checklist."""
        confirmed = [
            req for req in payload.requirements if req.status == RequirementStatus.CONFIRMED
        ]
        unresolved = [
            req for req in payload.requirements if req.status != RequirementStatus.CONFIRMED
        ]

        confirmed_facts = [
            {
                "requirement": r.requirement,
                "category": r.category,
                "source_quote": r.source_quote,
                "user_clarification": r.user_answer,
            }
            for r in confirmed
        ]
        unresolved_items = [
            {
                "requirement": r.requirement,
                "category": r.category,
                "status": r.status.value,
                "reason": r.ambiguity_reason,
                "user_note": r.user_answer,
            }
            for r in unresolved
        ]

        mode_label = (
            "Freelancer (emphasise scope, pages, branding, budget/payment, milestones, revisions)"
            if payload.mode == UserMode.FREELANCER
            else "Small Development Team (emphasise functional/non-functional specs, roles, stack, APIs, testing/deployment)"
        )

        user_prompt = (
            f"Mode: {mode_label}\n\n"
            f"Original client request:\n\"\"\"\n{payload.original_request}\n\"\"\"\n\n"
            f"Confirmed facts & user clarifications:\n{confirmed_facts}\n\n"
            f"Unresolved items (MUST be marked 'To be confirmed'):\n{unresolved_items}"
        )

        for attempt in range(2):
            instruction = BRIEF_SYSTEM_INSTRUCTION
            if attempt:
                instruction += (
                    '\n\nYour previous response had an invalid structure. '
                    'Return a JSON object with project_title as a string, sections as '
                    'an array of objects containing string title and content fields, '
                    'and checklist as an array of objects with string title, category, '
                    'and status_note fields. Do not use arrays or objects for text fields.'
                )
            raw_dict, meta = invoke_ai_json(
                self.gemini_client,
                system_instruction=instruction,
                user_prompt=user_prompt,
                temperature=0.1,
                model_id=payload.model_id,
            )
            try:
                parsed = RawBriefOutput.model_validate(raw_dict)
                break
            except ValidationError as exc:
                if attempt:
                    raise GeminiResponseError(
                        "The AI returned an invalid brief twice. Please try generating it again."
                    ) from exc

        sections = self._normalize_sections(parsed, unresolved)
        clarification_questions_list = self._build_clarification_questions_list(
            unresolved
        )
        checklist = self._normalize_checklist(parsed, confirmed, unresolved)

        return GenerateBriefResponse(
            project_title=parsed.project_title.strip() or "Project Brief",
            mode=payload.mode,
            sections=sections,
            checklist=checklist,
            clarification_questions_list=clarification_questions_list,
            human_review_notice=HUMAN_REVIEW_NOTICE,
            model_used=meta.model_id if meta else payload.model_id,
            provider_used=meta.provider if meta else None,
        )

    @staticmethod
    def _normalize_sections(
        parsed: RawBriefOutput, unresolved: List[RequirementRecord]
    ) -> List[BriefSection]:
        """Guarantee all 10 required sections exist and unresolved items are marked."""
        by_lower_title: Dict[str, str] = {}
        for sec in parsed.sections:
            key = sec.title.strip().lower()
            if key and sec.content.strip():
                by_lower_title[key] = sec.content.strip()

        unresolved_lines = [
            f"- {item.requirement} ({item.status.value}): To be confirmed"
            + (f" — {item.ambiguity_reason}" if item.ambiguity_reason else "")
            for item in unresolved
        ]
        questions_lines = [
            f"- Please confirm details for: {item.requirement} (To be confirmed)"
            for item in unresolved
        ]

        normalized: List[BriefSection] = []
        for idx, title in enumerate(REQUIRED_SECTION_TITLES, start=1):
            content = by_lower_title.get(title.lower(), "").strip()
            if not content:
                content = "To be confirmed (not provided in the client request)."

            # Deterministically ensure unresolved items are visible in Sections 9 & 10
            if title == "Unresolved decisions" and unresolved_lines:
                if "to be confirmed" not in content.lower():
                    content = f"{content}\n\n" + "\n".join(unresolved_lines)
            elif title == "Client clarification questions" and questions_lines:
                if "to be confirmed" not in content.lower():
                    content = f"{content}\n\n" + "\n".join(questions_lines)

            normalized.append(
                BriefSection(
                    id=f"sec_{idx}",
                    title=title,
                    content=content,
                )
            )

        return normalized

    @staticmethod
    def _build_clarification_questions_list(
        unresolved: List[RequirementRecord],
    ) -> List[str]:
        """Produce a clean copyable list of remaining client clarification questions."""
        if not unresolved:
            return []
        return [
            f"Please confirm {item.requirement}: {item.ambiguity_reason or 'Details needed (To be confirmed).'}"
            for item in unresolved
        ]

    @staticmethod
    def _normalize_checklist(
        parsed: RawBriefOutput,
        confirmed: List[RequirementRecord],
        unresolved: List[RequirementRecord],
    ) -> List[DeliverablesChecklistItem]:
        """Normalize checklist items and fall back cleanly if Gemini returned none."""
        items: List[DeliverablesChecklistItem] = []

        for idx, raw_item in enumerate(parsed.checklist, start=1):
            title = raw_item.title.strip()
            if not title:
                continue
            status_note = (
                "Confirmed"
                if raw_item.status_note.strip().lower() == "confirmed"
                else "To be confirmed"
            )
            items.append(
                DeliverablesChecklistItem(
                    id=f"chk_{idx}",
                    title=title,
                    category=raw_item.category.strip() or "Deliverable",
                    completed=False,
                    status_note=status_note,
                )
            )

        if not items:
            for item in confirmed:
                items.append(
                    DeliverablesChecklistItem(
                        id=f"chk_{len(items) + 1}",
                        title=f"Deliver / implement: {item.requirement}",
                        category=item.category,
                        completed=False,
                        status_note="Confirmed",
                    )
                )
            for item in unresolved:
                items.append(
                    DeliverablesChecklistItem(
                        id=f"chk_{len(items) + 1}",
                        title=f"Confirm with client: {item.requirement}",
                        category=item.category,
                        completed=False,
                        status_note="To be confirmed",
                    )
                )

        return items
