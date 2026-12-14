"""
Clarification question generation and requirement update/validation service.

Enforces BriefReady's Step 5 & Step 6 rules:
- Maximum 3 clarification rounds per project.
- Questions target only Unclear or Missing requirements.
- User answers are stored separately in `user_answer` while preserving
  `original_request` and `source_quote` unchanged.
- Non-committal answers (e.g. "TBD", "not sure") remain Unclear / "To be confirmed".
- AI suggestions are never promoted to Confirmed automatically.
"""

import re
from typing import Any, Dict, List, Optional, Tuple

from pydantic import ValidationError

from app.schemas.clarifications import (
    ApplyClarificationsRequest,
    ApplyClarificationsResponse,
    ClarificationAction,
    ClarificationQuestion,
    GenerateClarificationsRequest,
    GenerateClarificationsResponse,
    RawClarificationOutput,
)
from app.schemas.requirements import (
    ClarificationStatus,
    PriorityLevel,
    RequirementRecord,
    RequirementStatus,
    SourceType,
)
from app.services.ai_provider import AIProviderResponse, invoke_ai_json
from app.services.ai_router import AIRouter
from app.services.evidence_validator import compute_completeness
from app.services.gemini_client import GeminiResponseError

MAX_QUESTIONS_PER_ROUND = 4

# Phrases indicating the user has not yet made a concrete decision
NON_COMMITTAL_PATTERN = re.compile(
    r"^(?:tbd|tbc|to be confirmed|to be decided|not sure|unsure|idk|don'?t know|"
    r"do not know|maybe|later|pending|unknown|n/?a|none yet|undecided)\.?$",
    flags=re.IGNORECASE,
)

CLARIFICATION_SYSTEM_INSTRUCTION = """
You are BriefReady's Clarification Assistant.
Generate a short, prioritised list of up to 4 clear questions to resolve the most important Unclear or Missing requirements.

Rules:
- Only reference `requirement_id` values present in the provided unresolved requirements list.
- Ask concise, practical questions one topic at a time.
- Optionally provide 2-3 short `suggested_options` as neutral examples for the user to consider (these are AI suggestions, never confirmed facts).
- Do NOT repeat requirements already answered or skipped in previous rounds unless nothing else remains.

Return valid JSON matching:
{
  "questions": [
    {
      "requirement_id": "req_2",
      "question": "Clear single question for the user/client",
      "why_it_matters": "Brief explanation of why this decision affects scope or implementation",
      "suggested_options": ["Option A", "Option B"],
      "priority": "high" | "medium" | "low"
    }
  ]
}
""".strip()


class ClarificationService:
    """Handles generating clarification questions and validating user updates."""

    def __init__(self, gemini_client: Optional[Any] = None) -> None:
        self.gemini_client = gemini_client or AIRouter()

    def generate_questions_with_meta(
        self, payload: GenerateClarificationsRequest
    ) -> Tuple[GenerateClarificationsResponse, Optional[AIProviderResponse]]:
        """Generate up to 4 prioritised questions and return provider metadata."""
        unresolved = [
            req
            for req in payload.requirements
            if req.status != RequirementStatus.CONFIRMED
        ]
        if not unresolved:
            return (
                GenerateClarificationsResponse(
                    round_number=payload.round_number,
                    max_rounds=3,
                    questions=[],
                ),
                None,
            )

        answered_ids = {
            ans.requirement_id
            for ans in payload.previous_answers
            if ans.action == ClarificationAction.ANSWERED
        }
        already_asked_ids = {ans.requirement_id for ans in payload.previous_answers}

        # Prefer items not yet asked in earlier rounds; fall back to any unresolved item
        candidates = [req for req in unresolved if req.id not in already_asked_ids]
        if not candidates:
            candidates = [req for req in unresolved if req.id not in answered_ids]
        if not candidates:
            return (
                GenerateClarificationsResponse(
                    round_number=payload.round_number,
                    max_rounds=3,
                    questions=[],
                ),
                None,
            )

        unresolved_by_id: Dict[str, RequirementRecord] = {
            req.id: req for req in candidates
        }

        candidate_summary = [
            {
                "requirement_id": req.id,
                "requirement": req.requirement,
                "category": req.category,
                "status": req.status.value,
                "priority": req.priority.value,
                "source_quote": req.source_quote,
                "ambiguity_reason": req.ambiguity_reason,
            }
            for req in candidates
        ]

        user_prompt = (
            f"Mode: {payload.mode.value}\n"
            f"Clarification Round: {payload.round_number} of 3\n\n"
            f"Unresolved requirements:\n{candidate_summary}"
        )

        raw_dict, meta = invoke_ai_json(
            self.gemini_client,
            system_instruction=CLARIFICATION_SYSTEM_INSTRUCTION,
            user_prompt=user_prompt,
            temperature=0.1,
            model_id=payload.model_id,
        )

        try:
            parsed = RawClarificationOutput.model_validate(raw_dict)
        except ValidationError as exc:
            raise GeminiResponseError(
                "AI clarification output did not match the expected schema."
            ) from exc

        questions: List[ClarificationQuestion] = []
        seen_req_ids = set()

        for item in parsed.questions:
            target = unresolved_by_id.get(item.requirement_id)
            if not target or item.requirement_id in seen_req_ids:
                continue
            seen_req_ids.add(item.requirement_id)
            questions.append(
                ClarificationQuestion(
                    id=f"q_r{payload.round_number}_{len(questions) + 1}",
                    requirement_id=target.id,
                    target_status=target.status,
                    question=item.question.strip(),
                    why_it_matters=item.why_it_matters.strip(),
                    suggested_options=[
                        opt.strip() for opt in item.suggested_options if opt.strip()
                    ][:4],
                    priority=item.priority,
                )
            )
            if len(questions) >= MAX_QUESTIONS_PER_ROUND:
                break

        # Fallback if AI returned invalid/unmatched requirement IDs
        if not questions:
            priority_rank = {
                PriorityLevel.HIGH: 0,
                PriorityLevel.MEDIUM: 1,
                PriorityLevel.LOW: 2,
            }
            sorted_candidates = sorted(
                candidates, key=lambda r: priority_rank.get(r.priority, 1)
            )
            for target in sorted_candidates[:MAX_QUESTIONS_PER_ROUND]:
                questions.append(
                    ClarificationQuestion(
                        id=f"q_r{payload.round_number}_{len(questions) + 1}",
                        requirement_id=target.id,
                        target_status=target.status,
                        question=f"Can you clarify the exact details for: {target.requirement}?",
                        why_it_matters=(
                            target.ambiguity_reason
                            or "Resolving this removes ambiguity from the final project brief."
                        ),
                        suggested_options=[],
                        priority=target.priority,
                    )
                )

        return (
            GenerateClarificationsResponse(
                round_number=payload.round_number,
                max_rounds=3,
                questions=questions,
                model_used=meta.model_id if meta else payload.model_id,
                provider_used=meta.provider if meta else None,
            ),
            meta,
        )

    def generate_questions(
        self, payload: GenerateClarificationsRequest
    ) -> GenerateClarificationsResponse:
        """Generate up to 4 prioritised questions for Unclear/Missing items."""
        response, _ = self.generate_questions_with_meta(payload)
        return response

    def apply_answers(
        self, payload: ApplyClarificationsRequest
    ) -> ApplyClarificationsResponse:
        """
        Update requirement records with user clarification answers and revalidate.

        Original request text and source_quote values are never overwritten.
        """
        answers_by_req_id = {ans.requirement_id: ans for ans in payload.answers}
        updated_requirements: List[RequirementRecord] = []
        validation_notes: List[str] = []

        for req in payload.requirements:
            answer = answers_by_req_id.get(req.id)
            if not answer:
                updated_requirements.append(req)
                continue

            # Copy existing record without modifying original source_quote
            record = req.model_copy(deep=True)

            if answer.action == ClarificationAction.ANSWERED:
                cleaned_text = (answer.answer_text or "").strip()
                if not cleaned_text or NON_COMMITTAL_PATTERN.match(cleaned_text):
                    record.user_answer = cleaned_text or None
                    record.clarification_status = ClarificationStatus.UNDECIDED
                    if record.status == RequirementStatus.CONFIRMED:
                        record.status = RequirementStatus.UNCLEAR
                    validation_notes.append(
                        f"'{record.requirement}' remains marked 'To be confirmed' "
                        "because the response was empty or non-committal."
                    )
                else:
                    record.user_answer = cleaned_text
                    record.source_type = SourceType.USER_CLARIFICATION
                    record.clarification_status = ClarificationStatus.ANSWERED
                    record.status = RequirementStatus.CONFIRMED
                    record.ambiguity_reason = None
            elif answer.action == ClarificationAction.SKIPPED:
                record.clarification_status = ClarificationStatus.SKIPPED
                if record.status == RequirementStatus.CONFIRMED:
                    record.status = RequirementStatus.UNCLEAR
                validation_notes.append(
                    f"'{record.requirement}' was skipped and remains marked 'To be confirmed'."
                )
            else:
                record.clarification_status = ClarificationStatus.UNDECIDED
                if record.status == RequirementStatus.CONFIRMED:
                    record.status = RequirementStatus.UNCLEAR
                validation_notes.append(
                    f"'{record.requirement}' was marked undecided and remains 'To be confirmed'."
                )

            updated_requirements.append(record)

        return ApplyClarificationsResponse(
            original_request=payload.original_request,
            requirements=updated_requirements,
            completeness=compute_completeness(updated_requirements),
            validation_notes=validation_notes,
        )
