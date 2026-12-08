"""
Requirement extraction service.

Builds a mode-aware prompt for Gemini so extracted Confirmed, Unclear, and Missing
requirements reflect either Freelancer or Small Development Team priorities,
and parses the AI output into `RawAnalysisOutput` before evidence validation.
"""

from typing import Optional

from pydantic import ValidationError

from app.schemas.requirements import RawAnalysisOutput, UserMode
from app.services.gemini_client import GeminiClient, GeminiResponseError


MODE_PRIORITIES = {
    UserMode.FREELANCER: """
Mode: FREELANCER
Prioritise identifying and flagging missing or unclear information about:
- Project scope and pages
- Features and deliverables
- Design and branding references
- Content and asset ownership
- Budget and payment terms (if stated, or missing)
- Timeline and milestones
- Client vs freelancer responsibilities
- Revisions and acceptance criteria
""",
    UserMode.SMALL_TEAM: """
Mode: SMALL DEVELOPMENT TEAM
Prioritise identifying and flagging missing or unclear information about:
- Functional requirements
- Non-functional requirements (performance, security, availability, accessibility)
- User roles and permissions
- Technical constraints and preferred stack
- APIs, integrations and data models
- External dependencies
- Testing and deployment requirements
- Team/module responsibilities
- Acceptance criteria
""",
}

SYSTEM_INSTRUCTION = """
You are BriefReady, a careful project requirement analyst.
Your #1 rule: NEVER invent requirements, budgets, deadlines, tools, or scope, and NEVER label an assumption as Confirmed.

Classify every item into exactly one status:
1. "Confirmed": Explicitly and unambiguously stated in the client request. MUST include an exact verbatim substring `source_quote` copied from the client request.
2. "Unclear": Mentioned in the client request, but the meaning, scope, or details are ambiguous (including vague words like "modern", "simple", "user-friendly", "ASAP", "fast", "clean", "flexible"). MUST include an exact verbatim substring `source_quote` copied from the client request, plus `ambiguity_reason` explaining why it needs clarification.
3. "Missing": Important information for the selected mode that was NOT provided at all in the client request. `source_quote` MUST be null (never fabricate a quote for a Missing item). Include `ambiguity_reason` explaining why this missing decision matters.

Return valid JSON matching this exact structure:
{
  "requirements": [
    {
      "requirement": "Short clear requirement or missing decision title",
      "category": "Category name (e.g., Functional, Scope & Pages, Design & Branding, Technical Constraints, Integrations & Data, Timeline & Milestones, Budget & Payment, Responsibilities, Non-Functional, Roles & Permissions, Testing & Deployment, Acceptance Criteria)",
      "status": "Confirmed" | "Unclear" | "Missing",
      "source_quote": "exact verbatim quote from client request, or null if Missing",
      "ambiguity_reason": "why clarification or decision is needed, or null if Confirmed",
      "vague_terms": ["list of vague words found in this item, if any"],
      "priority": "high" | "medium" | "low"
    }
  ],
  "vague_terms_detected": ["all vague terms spotted in the request"]
}
""".strip()


class RequirementExtractor:
    """Calls Gemini to extract structured requirements from a raw client request."""

    def __init__(self, gemini_client: Optional[GeminiClient] = None) -> None:
        self.gemini_client = gemini_client or GeminiClient()

    def extract(self, client_request: str, mode: UserMode) -> RawAnalysisOutput:
        """Extract raw requirements using Gemini and validate the JSON shape."""
        mode_guidance = MODE_PRIORITIES[mode].strip()
        user_prompt = (
            f"{mode_guidance}\n\n"
            "Analyse the following client request strictly following the rules. "
            "Do not alter or invent facts.\n\n"
            f"CLIENT REQUEST:\n\"\"\"\n{client_request}\n\"\"\""
        )

        raw_dict = self.gemini_client.generate_json(
            system_instruction=SYSTEM_INSTRUCTION,
            user_prompt=user_prompt,
            temperature=0.1,
        )

        try:
            parsed = RawAnalysisOutput.model_validate(raw_dict)
        except ValidationError as exc:
            raise GeminiResponseError(
                "AI output did not match the required requirement schema."
            ) from exc

        if not parsed.requirements:
            raise GeminiResponseError(
                "AI analysis returned zero requirement items. Please try again."
            )

        return parsed
