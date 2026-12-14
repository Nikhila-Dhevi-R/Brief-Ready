"""Tests for Phases 4, 5, and 6: Clarifications, Brief Generation, Limits, and E2E Flow."""

from fastapi.testclient import TestClient
import pytest

from app.main import app
from app.routes.analyze import get_requirement_extractor
from app.routes.brief import get_brief_generator
from app.routes.clarifications import get_clarification_service
from app.services.brief_generator import REQUIRED_SECTION_TITLES, BriefGenerator
from app.services.clarification_service import ClarificationService
from app.services.requirement_extractor import RequirementExtractor

client = TestClient(app)


class StubGeminiClient:
    """Deterministic stub returning preset JSON dictionaries."""

    def __init__(self, payload: dict) -> None:
        self.payload = payload

    def generate_json(
        self, system_instruction: str, user_prompt: str, temperature: float = 0.1
    ) -> dict:
        return self.payload


SAMPLE_REQUEST = "Build a modern shopping website with payment integration."


def test_clarifications_reject_round_above_three() -> None:
    res = client.post(
        "/api/clarifications/generate",
        json={
            "original_request": SAMPLE_REQUEST,
            "mode": "freelancer",
            "requirements": [],
            "round_number": 4,
            "previous_answers": [],
        },
    )
    assert res.status_code == 422


def test_clarification_generate_filters_invalid_ids_and_falls_back() -> None:
    requirements = [
        {
            "id": "req_1",
            "requirement": "Shopping website",
            "category": "Scope & Pages",
            "status": "Confirmed",
            "source_quote": "shopping website",
            "source_type": "original_request",
            "priority": "high",
        },
        {
            "id": "req_2",
            "requirement": "Modern design expectations",
            "category": "Design & Branding",
            "status": "Unclear",
            "source_quote": "modern",
            "source_type": "original_request",
            "ambiguity_reason": "'modern' needs concrete examples.",
            "priority": "high",
        },
        {
            "id": "req_3",
            "requirement": "Preferred payment gateway",
            "category": "Integrations & Data",
            "status": "Missing",
            "source_quote": None,
            "source_type": "ai_suggestion",
            "ambiguity_reason": "Gateway choice affects integration effort.",
            "priority": "medium",
        },
    ]

    # Gemini returns only a bogus requirement ID -> fallback should produce valid questions
    app.dependency_overrides[get_clarification_service] = lambda: ClarificationService(
        gemini_client=StubGeminiClient(
            {
                "questions": [
                    {
                        "requirement_id": "req_nonexistent",
                        "question": "Bogus question?",
                        "why_it_matters": "Should be filtered",
                        "suggested_options": [],
                        "priority": "high",
                    }
                ]
            }
        )
    )
    try:
        res = client.post(
            "/api/clarifications/generate",
            json={
                "original_request": SAMPLE_REQUEST,
                "mode": "freelancer",
                "requirements": requirements,
                "round_number": 1,
                "previous_answers": [],
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["max_rounds"] == 3
        assert len(body["questions"]) == 2
        assert {q["requirement_id"] for q in body["questions"]} == {"req_2", "req_3"}
    finally:
        app.dependency_overrides.clear()


def test_apply_clarifications_preserves_original_and_revalidates_vague_answers() -> None:
    requirements = [
        {
            "id": "req_1",
            "requirement": "Modern design expectations",
            "category": "Design & Branding",
            "status": "Unclear",
            "source_quote": "modern",
            "source_type": "original_request",
            "ambiguity_reason": "Subjective wording",
            "priority": "high",
        },
        {
            "id": "req_2",
            "requirement": "Preferred payment gateway",
            "category": "Integrations & Data",
            "status": "Missing",
            "source_quote": None,
            "source_type": "ai_suggestion",
            "ambiguity_reason": "Gateway missing",
            "priority": "high",
        },
        {
            "id": "req_3",
            "requirement": "Delivery deadline",
            "category": "Timeline & Milestones",
            "status": "Missing",
            "source_quote": None,
            "source_type": "ai_suggestion",
            "ambiguity_reason": "No date given",
            "priority": "medium",
        },
    ]

    res = client.post(
        "/api/clarifications/apply",
        json={
            "original_request": SAMPLE_REQUEST,
            "mode": "freelancer",
            "requirements": requirements,
            "answers": [
                {
                    "question_id": "q_r1_1",
                    "requirement_id": "req_1",
                    "question": "What does modern mean?",
                    "action": "answered",
                    "answer_text": "Minimalist storefront inspired by Everlane",
                    "round_number": 1,
                },
                {
                    "question_id": "q_r1_2",
                    "requirement_id": "req_2",
                    "question": "Which payment gateway?",
                    "action": "answered",
                    "answer_text": "TBD",  # non-committal -> must stay unresolved!
                    "round_number": 1,
                },
                {
                    "question_id": "q_r1_3",
                    "requirement_id": "req_3",
                    "question": "Target launch date?",
                    "action": "skipped",
                    "answer_text": None,
                    "round_number": 1,
                },
            ],
        },
    )
    assert res.status_code == 200
    body = res.json()

    assert body["original_request"] == SAMPLE_REQUEST
    updated = {item["id"]: item for item in body["requirements"]}

    # req_1: concrete user answer promotes to Confirmed while preserving source_quote!
    assert updated["req_1"]["status"] == "Confirmed"
    assert updated["req_1"]["source_quote"] == "modern"
    assert updated["req_1"]["source_type"] == "user_clarification"
    assert updated["req_1"]["user_answer"] == "Minimalist storefront inspired by Everlane"

    # req_2: "TBD" remains Missing / To be confirmed
    assert updated["req_2"]["status"] == "Missing"
    assert updated["req_2"]["clarification_status"] == "undecided"

    # req_3: skipped stays Missing
    assert updated["req_3"]["status"] == "Missing"
    assert updated["req_3"]["clarification_status"] == "skipped"
    assert len(body["validation_notes"]) == 2


def test_end_to_end_pipeline_analyze_clarify_and_generate_brief() -> None:
    app.dependency_overrides[get_requirement_extractor] = lambda: RequirementExtractor(
        gemini_client=StubGeminiClient(
            {
                "requirements": [
                    {
                        "requirement": "Shopping website",
                        "category": "Scope & Pages",
                        "status": "Confirmed",
                        "source_quote": "shopping website",
                        "priority": "high",
                    },
                    {
                        "requirement": "Payment integration",
                        "category": "Functional",
                        "status": "Confirmed",
                        "source_quote": "payment integration",
                        "priority": "high",
                    },
                    {
                        "requirement": "Preferred payment gateway",
                        "category": "Integrations & Data",
                        "status": "Missing",
                        "source_quote": None,
                        "ambiguity_reason": "Gateway provider not specified.",
                        "priority": "high",
                    },
                ],
                "vague_terms_detected": ["modern"],
            }
        )
    )
    app.dependency_overrides[get_clarification_service] = lambda: ClarificationService(
        gemini_client=StubGeminiClient(
            {
                "questions": [
                    {
                        "requirement_id": "req_3",
                        "question": "Which payment gateway do you want to integrate?",
                        "why_it_matters": "Different gateways have different fees and SDKs.",
                        "suggested_options": ["Stripe", "Razorpay"],
                        "priority": "high",
                    }
                ]
            }
        )
    )
    app.dependency_overrides[get_brief_generator] = lambda: BriefGenerator(
        gemini_client=StubGeminiClient(
            {
                "project_title": "Shopping Website Project Brief",
                "sections": [
                    {
                        "title": "Project overview",
                        "content": "Build a shopping website with Stripe payment integration.",
                    }
                    # Deliberately omit remaining 9 sections to test deterministic normalization!
                ],
                "checklist": [
                    {
                        "title": "Configure Stripe checkout integration",
                        "category": "Integrations & Data",
                        "status_note": "Confirmed",
                    }
                ],
            }
        )
    )

    try:
        # Step 1: Analyze
        analyze_res = client.post(
            "/api/analyze",
            json={"client_request": SAMPLE_REQUEST, "mode": "small_team"},
        )
        assert analyze_res.status_code == 200
        analysis = analyze_res.json()

        # Step 2: Generate clarifications
        gen_q_res = client.post(
            "/api/clarifications/generate",
            json={
                "original_request": analysis["original_request"],
                "mode": analysis["mode"],
                "requirements": analysis["requirements"],
                "round_number": 1,
                "previous_answers": [],
            },
        )
        assert gen_q_res.status_code == 200
        q_id = gen_q_res.json()["questions"][0]["id"]

        # Step 3: Apply user answer
        apply_res = client.post(
            "/api/clarifications/apply",
            json={
                "original_request": analysis["original_request"],
                "mode": analysis["mode"],
                "requirements": analysis["requirements"],
                "answers": [
                    {
                        "question_id": q_id,
                        "requirement_id": "req_3",
                        "question": "Which payment gateway?",
                        "action": "answered",
                        "answer_text": "Stripe",
                        "round_number": 1,
                    }
                ],
            },
        )
        assert apply_res.status_code == 200
        updated = apply_res.json()
        assert updated["completeness"]["score_percent"] == 100

        # Step 4: Generate brief
        brief_res = client.post(
            "/api/brief/generate",
            json={
                "original_request": updated["original_request"],
                "mode": "small_team",
                "requirements": updated["requirements"],
                "clarification_history": [],
            },
        )
        assert brief_res.status_code == 200
        brief = brief_res.json()
        assert len(brief["sections"]) == 10
        assert [s["title"] for s in brief["sections"]] == REQUIRED_SECTION_TITLES
        assert brief["sections"][1]["content"].startswith("To be confirmed")
        assert len(brief["checklist"]) == 1
        assert "Human Review Required" in brief["human_review_notice"]
    finally:
        app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def authenticated_workflow():
    from app.routes.auth import current_user
    app.dependency_overrides[current_user] = lambda: {'name': 'Test'}
    yield
    app.dependency_overrides.clear()

class SequenceBriefClient:
    def __init__(self, outputs):
        self.outputs = iter(outputs)
        self.calls = []

    def generate_json(self, system_instruction, user_prompt, temperature=0.1):
        self.calls.append((system_instruction, user_prompt))
        return next(self.outputs)


def test_brief_retries_schema_mismatch_and_returns_validated_result():
    provider = SequenceBriefClient([
        {'project_title': 'Example', 'sections': [{'title': 'Project overview', 'content': ['A list instead of text']}], 'checklist': []},
        {'project_title': 'Example', 'sections': [{'title': 'Project overview', 'content': 'A shopping website.'}], 'checklist': []},
    ])
    app.dependency_overrides[get_brief_generator] = lambda: BriefGenerator(gemini_client=provider)
    response = client.post('/api/brief/generate', json={'original_request': SAMPLE_REQUEST, 'mode': 'freelancer', 'requirements': [], 'clarification_history': []})
    assert response.status_code == 200, response.text
    assert response.json()['sections'][0]['content'] == 'A shopping website.'
    assert len(provider.calls) == 2


def test_brief_rejects_invalid_output_after_one_retry():
    provider = SequenceBriefClient([{'sections': 'invalid'}, {'sections': 'invalid'}])
    app.dependency_overrides[get_brief_generator] = lambda: BriefGenerator(gemini_client=provider)
    response = client.post('/api/brief/generate', json={'original_request': SAMPLE_REQUEST, 'mode': 'freelancer', 'requirements': [], 'clarification_history': []})
    assert response.status_code == 502
    assert len(provider.calls) == 2
