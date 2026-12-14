import io

from fastapi.testclient import TestClient
from pypdf import PdfReader

from app.main import create_app
from app.routes import auth, collaboration, projects


def _setup_clients(tmp_path, monkeypatch):
    db_path = tmp_path / "handover_test.sqlite3"
    monkeypatch.setattr(auth, "DB_PATH", db_path)
    monkeypatch.setattr(projects, "DB_PATH", db_path)
    monkeypatch.setattr(collaboration, "DB_PATH", db_path)
    app = create_app()
    client = TestClient(app)
    res = client.post(
        "/api/auth/signup",
        json={
            "name": "Alice",
            "email": "alice@example.com",
            "password": "alicepassword",
            "stage": "startup",
        },
    )
    assert res.status_code == 201
    return client


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    reader = PdfReader(io.BytesIO(pdf_bytes))
    assert len(reader.pages) >= 1
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def test_handover_contains_only_handover_sections_and_excludes_raw_specs(tmp_path, monkeypatch):
    client = _setup_clients(tmp_path, monkeypatch)

    document = {
        "projectOverview": "Inventory portal for regional warehouse operations.",
        "projectPurpose": "Eliminate manual spreadsheet stock reconciliation.",
        "projectScope": "Web dashboard, barcode scan import, and weekly stock alerts.",
        "implementedFunctionality": ["User authentication and role-based dashboard"],
        "technicalArchitecture": "React + Vite frontend, FastAPI backend, PostgreSQL database.",
        "technicalDecisions": ["Use cookie-based HTTP-only sessions instead of localStorage JWTs."],
        "dependencies": ["PostgreSQL 16", "SendGrid SMTP relay"],
        "knownIssues": ["CSV uploads above 25MB require chunked streaming."],
        "maintenanceNotes": ["Run migrate.py automatically on application startup."],
        "nextSteps": ["Complete supplier webhook retries before production launch."],
        "originalClientRequest": "UNIQUE_RAW_CLIENT_REQUEST_DO_NOT_LEAK_INTO_HANDOVER",
        "confirmedRequirements": [
            {"id": "req-1", "requirement": "CONFIRMED_REQ_SPEC_SHOULD_NOT_DUMP", "status": "Confirmed"}
        ],
        "unclearRequirements": [
            {"id": "req-2", "requirement": "UNCLEAR_REQ_SHOULD_NOT_DUMP", "status": "Unclear"}
        ],
        "missingInformation": [
            {"id": "req-3", "requirement": "MISSING_INFO_SHOULD_NOT_DUMP", "status": "Missing"}
        ],
        "clarificationResponses": [
            {"question_id": "q1", "answer": "CLARIFICATION_TRANSCRIPT_SHOULD_NOT_DUMP"}
        ],
        "importantDiscussions": [
            {"role": "user", "content": "RAW_CHAT_MESSAGE_SHOULD_NOT_LEAK"}
        ],
        "approvedBrief": {
            "project_title": "Warehouse Portal",
            "sections": [
                {"id": "1", "title": "Project overview", "content": "Inventory portal overview."},
                {"id": "2", "title": "Functional requirements", "content": "FULL_FUNCTIONAL_SPEC_SHOULD_NOT_DUMP"},
                {"id": "3", "title": "Non-functional requirements", "content": "FULL_NFR_SPEC_SHOULD_NOT_DUMP"},
                {"id": "4", "title": "Client clarification questions", "content": "CLIENT_QUESTIONS_SHOULD_NOT_DUMP"},
            ],
        },
        "deliverablesChecklist": [
            {"id": "d1", "title": "Role-based login flow", "category": "Auth", "completed": True, "status_note": "Confirmed"},
            {"id": "d2", "title": "Pending supplier sync", "category": "Sync", "completed": False, "status_note": "Confirmed"},
        ],
    }

    created = client.post("/api/projects", json={"title": "Warehouse Portal", "document": document})
    assert created.status_code == 200
    project_id = created.json()["id"]

    progress = client.post(
        f"/api/projects/{project_id}/progress",
        json={"status": "In Progress", "category": "Task", "title": "Build CSV importer", "notes": "Streaming parser underway."},
    )
    assert progress.status_code == 200

    handover = client.get(f"/api/projects/{project_id}/handover")
    assert handover.status_code == 200
    payload = handover.json()
    markdown = payload["markdown"]

    expected_headings = [
        "1. Project Title and Overview",
        "2. Project Purpose and Objectives",
        "3. Project Scope",
        "4. Implemented Features and Functionality",
        "5. Current Development Progress",
        "6. Technical Architecture and Technology Stack",
        "7. Important Technical Decisions",
        "8. Dependencies and Integrations",
        "9. Pending Tasks and Outstanding Work",
        "10. Known Issues and Limitations",
        "11. Maintenance Notes",
        "12. Next Development Steps",
    ]
    for heading in expected_headings:
        assert heading in markdown

    forbidden_strings = [
        "UNIQUE_RAW_CLIENT_REQUEST_DO_NOT_LEAK_INTO_HANDOVER",
        "CONFIRMED_REQ_SPEC_SHOULD_NOT_DUMP",
        "UNCLEAR_REQ_SHOULD_NOT_DUMP",
        "MISSING_INFO_SHOULD_NOT_DUMP",
        "CLARIFICATION_TRANSCRIPT_SHOULD_NOT_DUMP",
        "RAW_CHAT_MESSAGE_SHOULD_NOT_LEAK",
        "FULL_FUNCTIONAL_SPEC_SHOULD_NOT_DUMP",
        "FULL_NFR_SPEC_SHOULD_NOT_DUMP",
        "CLIENT_QUESTIONS_SHOULD_NOT_DUMP",
    ]
    for forbidden in forbidden_strings:
        assert forbidden not in markdown

    pdf_res = client.get(f"/api/projects/{project_id}/handover/pdf")
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert "BriefReady_Warehouse_Portal_Handover.pdf" in pdf_res.headers["content-disposition"]
    assert pdf_res.content.startswith(b"%PDF")

    extracted = _extract_pdf_text(pdf_res.content)
    assert "Warehouse Portal" in extracted
    assert "Page 1 of" in extracted
    assert "Project Title and Overview" in extracted
    assert "Next Development Steps" in extracted
    assert "Use cookie-based HTTP-only sessions" in extracted
    for forbidden in forbidden_strings:
        assert forbidden not in extracted


def test_handover_pdf_matches_edited_preview_and_handles_missing_sections(tmp_path, monkeypatch):
    client = _setup_clients(tmp_path, monkeypatch)

    created = client.post("/api/projects", json={"title": "Minimal Project", "document": {}})
    assert created.status_code == 200
    project_id = created.json()["id"]

    handover = client.get(f"/api/projects/{project_id}/handover")
    assert handover.status_code == 200
    markdown = handover.json()["markdown"]
    assert "Not recorded in project documentation." in markdown
    assert "No implemented features recorded yet." in markdown
    assert "No known issues or limitations recorded." in markdown

    edited_preview = markdown + "\n\n## 13. Handover Sign-Off\nVerified by Alice for release."
    pdf_res = client.post(
        f"/api/projects/{project_id}/handover/pdf",
        json={"markdown": edited_preview},
    )
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"

    extracted = _extract_pdf_text(pdf_res.content)
    assert "Handover Sign-Off" in extracted
    assert "Verified by Alice for release." in extracted
    assert "Page 1 of" in extracted
