"""
Evidence and status validation service.

This is BriefReady's trust guardrail: raw AI responses never go straight to
the user unchecked. Every extracted item is checked against `original_request`:
- Missing items MUST have source_quote = None and source_type = ai_suggestion.
- Confirmed items MUST have a verifiable source_quote in original_request;
  otherwise they are downgraded to Unclear with a clear warning.
- Unclear items with fabricated or unverified quotes have source_quote cleared.
"""

import re
from typing import List, Optional, Tuple

from app.schemas.requirements import (
    AnalyzeResponse,
    ClarificationStatus,
    CompletenessSummary,
    RawAnalysisOutput,
    RawExtractedRequirement,
    RequirementRecord,
    RequirementStatus,
    SourceType,
    UserMode,
)

# Common ambiguous terms that frequently hide unstated client expectations
COMMON_VAGUE_TERMS = [
    "modern",
    "simple",
    "user-friendly",
    "user friendly",
    "asap",
    "soon",
    "clean",
    "nice",
    "fast",
    "intuitive",
    "flexible",
    "scalable",
    "seamless",
    "professional",
    "affordable",
    "minimal",
    "sleek",
    "best",
]

COMPLETENESS_GUIDANCE_NOTE = (
    "Guidance only: this percentage reflects how many identified items are "
    "currently confirmed or clarified—it is not a guarantee that the project "
    "scope is complete or ready to start without human review."
)


def find_verbatim_quote(original_request: str, candidate_quote: Optional[str]) -> Optional[str]:
    """
    Verify that `candidate_quote` exists in `original_request`.

    1. Checks exact substring match first.
    2. Falls back to case-insensitive + collapsed-whitespace regex match against
       `original_request` and returns the exact slice from `original_request`.
    3. Returns None if no reliable evidence exists in the original text.
    """
    if not candidate_quote:
        return None

    cleaned = candidate_quote.strip().strip('"').strip("'")
    if len(cleaned) < 2:
        return None

    if cleaned in original_request:
        return cleaned

    # Allow minor whitespace or casing differences while returning verbatim original text
    tokens = [re.escape(part) for part in cleaned.split()]
    if not tokens:
        return None

    pattern = r"\s+".join(tokens)
    match = re.search(pattern, original_request, flags=re.IGNORECASE)
    if match:
        return original_request[match.start() : match.end()]

    return None


def detect_vague_terms_in_text(original_request: str, ai_terms: List[str]) -> List[str]:
    """Combine AI-spotted vague terms with deterministic detection in the request."""
    seen = set()
    detected: List[str] = []

    for term in ai_terms:
        normalized = term.strip()
        if normalized and normalized.lower() not in seen:
            seen.add(normalized.lower())
            detected.append(normalized)

    for term in COMMON_VAGUE_TERMS:
        pattern = rf"\b{re.escape(term)}\b"
        match = re.search(pattern, original_request, flags=re.IGNORECASE)
        if match and term.lower() not in seen:
            seen.add(term.lower())
            detected.append(original_request[match.start() : match.end()])

    return detected


def compute_completeness(requirements: List[RequirementRecord]) -> CompletenessSummary:
    """Calculate status counts and a transparent completeness guidance score."""
    confirmed_count = sum(
        1 for item in requirements if item.status == RequirementStatus.CONFIRMED
    )
    unclear_count = sum(
        1 for item in requirements if item.status == RequirementStatus.UNCLEAR
    )
    missing_count = sum(
        1 for item in requirements if item.status == RequirementStatus.MISSING
    )
    total_count = len(requirements)

    score_percent = round((confirmed_count / total_count) * 100) if total_count > 0 else 0

    return CompletenessSummary(
        confirmed_count=confirmed_count,
        unclear_count=unclear_count,
        missing_count=missing_count,
        total_count=total_count,
        score_percent=score_percent,
        guidance_note=COMPLETENESS_GUIDANCE_NOTE,
    )


class EvidenceValidator:
    """Validates and normalizes AI-extracted requirements against original text."""

    def validate(
        self,
        original_request: str,
        mode: UserMode,
        raw_output: RawAnalysisOutput,
    ) -> AnalyzeResponse:
        """Verify evidence quotes, prevent ungrounded Confirmed claims, and build response."""
        validated_items: List[RequirementRecord] = []
        warnings: List[str] = []
        seen_keys = set()

        for raw_item in raw_output.requirements:
            dedupe_key = (raw_item.requirement.strip().lower(), raw_item.status)
            if dedupe_key in seen_keys:
                continue
            seen_keys.add(dedupe_key)

            record, warning = self._validate_single_item(
                index=len(validated_items) + 1,
                original_request=original_request,
                raw_item=raw_item,
            )
            validated_items.append(record)
            if warning:
                warnings.append(warning)

        vague_terms = detect_vague_terms_in_text(
            original_request=original_request,
            ai_terms=raw_output.vague_terms_detected,
        )

        return AnalyzeResponse(
            original_request=original_request,
            mode=mode,
            requirements=validated_items,
            vague_terms_detected=vague_terms,
            completeness=compute_completeness(validated_items),
            warnings=warnings,
        )

    @staticmethod
    def _validate_single_item(
        index: int,
        original_request: str,
        raw_item: RawExtractedRequirement,
    ) -> Tuple[RequirementRecord, Optional[str]]:
        """Apply strict evidence rules to one extracted requirement."""
        req_id = f"req_{index}"
        requirement_text = raw_item.requirement.strip()
        category = raw_item.category.strip() or "General"
        vague_terms = [t.strip() for t in raw_item.vague_terms if t and t.strip()]

        if raw_item.status == RequirementStatus.MISSING:
            # Missing requirements must NEVER carry a fabricated source quote
            reason = (
                raw_item.ambiguity_reason.strip()
                if raw_item.ambiguity_reason
                else "Important decision not specified in the client request."
            )
            return (
                RequirementRecord(
                    id=req_id,
                    requirement=requirement_text,
                    category=category,
                    status=RequirementStatus.MISSING,
                    source_quote=None,
                    source_type=SourceType.AI_SUGGESTION,
                    ambiguity_reason=reason,
                    vague_terms=vague_terms,
                    priority=raw_item.priority,
                    user_answer=None,
                    clarification_status=ClarificationStatus.PENDING,
                ),
                None,
            )

        verified_quote = find_verbatim_quote(original_request, raw_item.source_quote)

        if raw_item.status == RequirementStatus.CONFIRMED:
            if verified_quote:
                return (
                    RequirementRecord(
                        id=req_id,
                        requirement=requirement_text,
                        category=category,
                        status=RequirementStatus.CONFIRMED,
                        source_quote=verified_quote,
                        source_type=SourceType.ORIGINAL_REQUEST,
                        ambiguity_reason=None,
                        vague_terms=vague_terms,
                        priority=raw_item.priority,
                        user_answer=None,
                        clarification_status=ClarificationStatus.PENDING,
                    ),
                    None,
                )

            # Downgrade unverified Confirmed claim to Unclear so assumptions are never treated as facts
            warning = (
                f"Downgraded '{requirement_text}' from Confirmed to Unclear because "
                "no exact supporting phrase was found in the original request."
            )
            return (
                RequirementRecord(
                    id=req_id,
                    requirement=requirement_text,
                    category=category,
                    status=RequirementStatus.UNCLEAR,
                    source_quote=None,
                    source_type=SourceType.AI_SUGGESTION,
                    ambiguity_reason=(
                        "No exact supporting quote found in the original request; "
                        "please confirm directly with the client."
                    ),
                    vague_terms=vague_terms,
                    priority=raw_item.priority,
                    user_answer=None,
                    clarification_status=ClarificationStatus.PENDING,
                ),
                warning,
            )

        # Status is UNCLEAR
        source_type = (
            SourceType.ORIGINAL_REQUEST
            if verified_quote
            else SourceType.AI_SUGGESTION
        )
        reason = (
            raw_item.ambiguity_reason.strip()
            if raw_item.ambiguity_reason
            else "Mentioned in the request, but details or expectations need clarification."
        )
        return (
            RequirementRecord(
                id=req_id,
                requirement=requirement_text,
                category=category,
                status=RequirementStatus.UNCLEAR,
                source_quote=verified_quote,
                source_type=source_type,
                ambiguity_reason=reason,
                vague_terms=vague_terms,
                priority=raw_item.priority,
                user_answer=None,
                clarification_status=ClarificationStatus.PENDING,
            ),
            None,
        )
