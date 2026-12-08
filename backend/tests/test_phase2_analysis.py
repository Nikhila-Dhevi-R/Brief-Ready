"""Tests for Phase 2: Gemini client, requirement extraction, schemas, and evidence validation."""

from fastapi.testclient import TestClient
import httpx
import pytest

from app.config import Settings
from app.main import app
from app.routes.analyze import get_requirement_extractor
from app.routes.auth import current_user
from app.schemas.requirements import (
    RawAnalysisOutput,
    RawExtractedRequirement,
    RequirementStatus,
    SourceType,
    UserMode,
)
from app.services.evidence_validator import EvidenceValidator
from app.services.gemini_client import (
    GeminiClient,
    GeminiConfigurationError,
    GeminiRateLimitError,
    GeminiResponseError,
)
from app.services.requirement_extractor import RequirementExtractor

client = TestClient(app)


@pytest.fixture(autouse=True)
def authenticated_analysis():
    app.dependency_overrides[current_user] = lambda: {'name': 'Test'}
    yield
    app.dependency_overrides.clear()


class StubGeminiClient:
    """Fake Gemini client returning deterministic JSON for testing."""

    def __init__(self, payload: dict) -> None:
        self.payload = payload

    def generate_json(self, system_instruction: str, user_prompt: str, temperature: float = 0.1) -> dict:
        return self.payload


class FailingGeminiClient:
    """Fake Gemini client raising a specific GeminiError."""

    def __init__(self, error: Exception) -> None:
        self.error = error

    def generate_json(self, system_instruction: str, user_prompt: str, temperature: float = 0.1) -> dict:
        raise self.error


def test_analyze_rejects_empty_and_oversized_requests() -> None:
    empty_res = client.post("/api/analyze", json={"client_request": "   \n  ", "mode": "freelancer"})
    assert empty_res.status_code == 422

    too_long = "a" * 5001
    long_res = client.post("/api/analyze", json={"client_request": too_long, "mode": "small_team"})
    assert long_res.status_code == 422


def test_gemini_client_missing_key_raises_config_error() -> None:
    settings = Settings(gemini_api_key="your_gemini_api_key_here")
    gc = GeminiClient(settings=settings)
    try:
        gc.generate_json("sys", "user")
        assert False, "Expected GeminiConfigurationError"
    except GeminiConfigurationError as exc:
        assert exc.status_code == 503


def test_gemini_client_parses_fenced_json_and_handles_empty_candidates() -> None:
    parsed = GeminiClient._parse_gemini_response(
        {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {"text": '```json\n{"requirements": [], "vague_terms_detected": []}\n```'}
                        ]
                    }
                }
            ]
        }
    )
    assert parsed == {"requirements": [], "vague_terms_detected": []}

    try:
        GeminiClient._parse_gemini_response({"candidates": []})
        assert False, "Expected GeminiResponseError"
    except GeminiResponseError as exc:
        assert exc.status_code == 502


def test_evidence_validator_downgrades_unverified_confirmed_and_strips_missing_quotes() -> None:
    original = "Build a modern shopping website with payment integration ASAP."
    raw = RawAnalysisOutput(
        requirements=[
            RawExtractedRequirement(
                requirement="Shopping website",
                category="Scope & Pages",
                status=RequirementStatus.CONFIRMED,
                source_quote="shopping   website",  # whitespace difference should match verbatim slice
            ),
            RawExtractedRequirement(
                requirement="React and PostgreSQL stack",  # hallucinated Confirmed!
                category="Technical Constraints",
                status=RequirementStatus.CONFIRMED,
                source_quote="using React and PostgreSQL",
            ),
            RawExtractedRequirement(
                requirement="Modern visual design",
                category="Design & Branding",
                status=RequirementStatus.UNCLEAR,
                source_quote="modern",
                ambiguity_reason="'modern' is subjective and needs reference examples.",
                vague_terms=["modern"],
            ),
            RawExtractedRequirement(
                requirement="Preferred payment gateway",
                category="Integrations & Data",
                status=RequirementStatus.MISSING,
                source_quote="Stripe or Razorpay",  # must be stripped!
                ambiguity_reason="Payment provider is not specified.",
            ),
        ],
        vague_terms_detected=["modern"],
    )

    validator = EvidenceValidator()
    result = validator.validate(original_request=original, mode=UserMode.FREELANCER, raw_output=raw)

    assert result.original_request == original
    assert len(result.requirements) == 4

    # 1. Valid Confirmed item keeps verbatim quote
    assert result.requirements[0].status == RequirementStatus.CONFIRMED
    assert result.requirements[0].source_quote == "shopping website"
    assert result.requirements[0].source_type == SourceType.ORIGINAL_REQUEST

    # 2. Hallucinated Confirmed item downgraded to Unclear with warning
    assert result.requirements[1].status == RequirementStatus.UNCLEAR
    assert result.requirements[1].source_quote is None
    assert result.requirements[1].source_type == SourceType.AI_SUGGESTION
    assert len(result.warnings) == 1

    # 3. Unclear item keeps quote
    assert result.requirements[2].status == RequirementStatus.UNCLEAR
    assert result.requirements[2].source_quote == "modern"

    # 4. Missing item has source_quote forced to None
    assert result.requirements[3].status == RequirementStatus.MISSING
    assert result.requirements[3].source_quote is None
    assert result.requirements[3].source_type == SourceType.AI_SUGGESTION

    # Deterministic vague-term detection should also spot ASAP
    lower_vague = [t.lower() for t in result.vague_terms_detected]
    assert "modern" in lower_vague
    assert "asap" in lower_vague

    # Completeness reflects 1 confirmed out of 4
    assert result.completeness.confirmed_count == 1
    assert result.completeness.unclear_count == 2
    assert result.completeness.missing_count == 1
    assert result.completeness.score_percent == 25
    assert "guidance" in result.completeness.guidance_note.lower()


def test_analyze_endpoint_with_mocked_extractor() -> None:
    stub_payload = {
        "requirements": [
            {
                "requirement": "Payment integration",
                "category": "Functional",
                "status": "Confirmed",
                "source_quote": "with payment integration",
                "ambiguity_reason": None,
                "vague_terms": [],
                "priority": "high",
            },
            {
                "requirement": "Number of pages",
                "category": "Scope & Pages",
                "status": "Missing",
                "source_quote": None,
                "ambiguity_reason": "Page count and sitemap are needed to estimate scope.",
                "vague_terms": [],
                "priority": "high",
            },
        ],
        "vague_terms_detected": ["modern"],
    }

    app.dependency_overrides[get_requirement_extractor] = lambda: RequirementExtractor(
        gemini_client=StubGeminiClient(stub_payload)
    )
    try:
        res = client.post(
            "/api/analyze",
            json={
                "client_request": "  Build a modern shopping website with payment integration. ",
                "mode": "small_team",
            },
        )
        assert res.status_code == 200
        body = res.json()
        # Original request preserved verbatim including leading/trailing spaces
        assert body["original_request"] == "  Build a modern shopping website with payment integration. "
        assert body["mode"] == "small_team"
        assert body["requirements"][0]["status"] == "Confirmed"
        assert body["requirements"][1]["status"] == "Missing"
        assert body["requirements"][1]["source_quote"] is None
    finally:
        app.dependency_overrides.clear()


def test_analyze_endpoint_propagates_rate_limit_error() -> None:
    app.dependency_overrides[get_requirement_extractor] = lambda: RequirementExtractor(
        gemini_client=FailingGeminiClient(GeminiRateLimitError("Rate limit exceeded"))
    )
    try:
        res = client.post(
            "/api/analyze",
            json={"client_request": "Build an inventory dashboard.", "mode": "freelancer"},
        )
        assert res.status_code == 429
        assert "Rate limit" in res.json()["detail"]
    finally:
        app.dependency_overrides.clear()

