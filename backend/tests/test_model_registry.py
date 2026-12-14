"""Regression coverage for obsolete Gemini selections in config and saved workflows."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.database import open_database
from app.main import create_app
from app.routes import models
from app.routes.analyze import get_requirement_extractor
from app.routes.auth import current_user
from app.services.ai_router import AIRouter
from app.services.model_registry import ModelRegistry
from app.services.requirement_extractor import RequirementExtractor


@pytest.fixture
def settings():
    return Settings(
        _env_file=None,
        gemini_api_key="test-key",
        gemini_model="gemini-3.5-flash-lite",
        openai_api_key="",
        default_ai_model="",
        database_url="",
    )


@pytest.fixture
def client(settings, tmp_path, monkeypatch):
    monkeypatch.setattr(models, "DB_PATH", tmp_path / "models.sqlite3")
    monkeypatch.setattr("app.database.get_settings", lambda: settings)
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[current_user] = lambda: {"id": 1, "name": "Test User"}
    app.dependency_overrides[get_requirement_extractor] = lambda: RequirementExtractor(
        gemini_client=AIRouter(settings=settings)
    )
    with TestClient(app) as test_client:
        yield test_client


def test_catalog_does_not_offer_obsolete_gemini_selections(client):
    response = client.get("/api/models")
    assert response.status_code == 200
    catalog = response.json()
    ids = {model["id"] for model in catalog["models"]}
    assert ids.isdisjoint({
        "gemini:gemini-2.5-flash-lite",
        "gemini:gemini-2.5-flash",
        "gemini:gemini-2.5-pro",
    })
    assert catalog["default_model_id"] == "gemini:gemini-3.5-flash-lite"
    assert catalog["default_model_id"] in ids


@pytest.mark.parametrize("configured, replacement", [
    ("gemini-2.5-flash-lite", "gemini:gemini-3.5-flash-lite"),
    ("gemini-2.5-flash", "gemini:gemini-3.5-flash-lite"),
    ("gemini-2.5-pro", "gemini:gemini-3.8-flash"),
])
def test_legacy_environment_model_resolves_without_reintroducing_old_options(
    settings, configured, replacement
):
    settings.gemini_model = configured
    catalog = ModelRegistry(settings).get_catalog_response()
    assert catalog.default_model_id == replacement
    assert f"gemini:{configured}" not in {model.id for model in catalog.models}
    selected = next(model for model in catalog.models if model.id == replacement)
    assert selected.configuration.is_env_default


def test_explicit_legacy_default_preserves_the_selected_model_family(settings):
    settings.default_ai_model = "gemini:gemini-2.5-pro"
    assert ModelRegistry(settings).get_default_model_id() == "gemini:gemini-3.8-flash"


@pytest.mark.parametrize("selected, replacement", [
    ("gemini:gemini-2.5-flash-lite", "gemini-3.5-flash-lite"),
    ("gemini-2.5-flash-lite", "gemini-3.5-flash-lite"),
    ("gemini:gemini-2.5-flash", "gemini-3.5-flash-lite"),
    ("gemini:gemini-2.5-pro", "gemini-3.8-flash"),
])
def test_analysis_from_an_old_browser_selection_calls_the_replacement(
    client, monkeypatch, selected, replacement
):
    requested_paths = []
    analysis = {
        "requirements": [{
            "requirement": "Shopping website",
            "category": "Scope & Pages",
            "status": "Confirmed",
            "source_quote": "shopping website",
            "priority": "high",
        }],
        "vague_terms_detected": [],
    }

    def provider_response(request):
        requested_paths.append(request.url.path)
        if request.url.path != f"/v1beta/models/{replacement}:generateContent":
            return httpx.Response(404, json={"error": {"message": "Model unavailable"}})
        return httpx.Response(200, json={
            "candidates": [{"content": {"parts": [{"text": json.dumps(analysis)}]}}],
            "usageMetadata": {
                "promptTokenCount": 10, "candidatesTokenCount": 20, "totalTokenCount": 30,
            },
        })

    real_client = httpx.Client
    monkeypatch.setattr(
        "app.services.gemini_client.httpx.Client",
        lambda **kwargs: real_client(transport=httpx.MockTransport(provider_response), **kwargs),
    )
    response = client.post("/api/analyze", json={
        "client_request": "Build a shopping website with payment integration.",
        "mode": "freelancer",
        "model_id": selected,
    })
    assert response.status_code == 200, response.text
    assert response.json()["model_used"] == f"gemini:{replacement}"
    assert response.json()["requirements"][0]["status"] == "Confirmed"
    assert requested_paths == [f"/v1beta/models/{replacement}:generateContent"]


def test_existing_saved_preference_returns_the_current_model(client):
    with open_database(models.DB_PATH) as conn:
        conn.execute(
            "INSERT INTO user_model_preferences VALUES (?, ?, ?)",
            ("1", "gemini:gemini-2.5-flash-lite", "2026-01-01"),
        )
        conn.commit()
    response = client.get("/api/models/preference")
    assert response.status_code == 200
    assert response.json()["model_id"] == "gemini:gemini-3.5-flash-lite"


def test_saving_an_old_browser_selection_stores_the_current_model(client):
    response = client.put("/api/models/preference", json={
        "model_id": "gemini:gemini-2.5-flash-lite",
    })
    assert response.status_code == 200
    assert response.json()["model_id"] == "gemini:gemini-3.5-flash-lite"
    with open_database(models.DB_PATH) as conn:
        row = conn.execute("SELECT model_id FROM user_model_preferences WHERE user_id=?", ("1",)).fetchone()
    assert row["model_id"] == "gemini:gemini-3.5-flash-lite"


def test_unknown_selection_is_rejected_instead_of_silently_using_another_model(client):
    response = client.put("/api/models/preference", json={"model_id": "gemini:unknown-model"})
    assert response.status_code == 400


def test_custom_environment_model_remains_selectable(settings):
    settings.gemini_model = "custom-model"
    registry = ModelRegistry(settings)
    assert registry.get_default_model_id() == "gemini:custom-model"
    assert registry.get_model("gemini:custom-model").model_identifier == "custom-model"
