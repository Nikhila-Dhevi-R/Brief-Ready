"""AI model catalog route (`GET /api/models`)."""

from fastapi import APIRouter, Depends, HTTPException
from datetime import datetime, timezone
from pathlib import Path
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.database import open_database
from app.routes.auth import current_user
from app.schemas.models import ModelsCatalogResponse
from app.services.model_registry import ModelRegistry

router = APIRouter(prefix="/models", tags=["Models"])

DB_PATH = Path(__file__).resolve().parents[2] / 'briefready_auth.sqlite3'


def get_model_registry(settings: Settings = Depends(get_settings)) -> ModelRegistry:
    """FastAPI dependency returning the central model registry."""
    return ModelRegistry(settings=settings)


@router.get("", response_model=ModelsCatalogResponse)
def list_models(
    registry: ModelRegistry = Depends(get_model_registry),
) -> ModelsCatalogResponse:
    """
    Return provider availability and only models that are configured and available.

    Never exposes API keys or secret credentials.
    """
    return registry.get_catalog_response()


class ModelPreferenceRequest(BaseModel):
    model_id: str = Field(min_length=1, max_length=200)


@router.get('/preference')
def get_model_preference(
    user=Depends(current_user),
    registry: ModelRegistry = Depends(get_model_registry),
):
    uid = str(user['id'])
    with open_database(DB_PATH) as conn:
        row = conn.execute(
            'SELECT model_id FROM user_model_preferences WHERE user_id=?', (uid,)
        ).fetchone()
    if row:
        model = registry.get_model(row['model_id'])
        if model and model.available:
            return {'model_id': model.id}
    return {'model_id': registry.get_default_model_id()}


@router.put('/preference')
def set_model_preference(
    payload: ModelPreferenceRequest,
    user=Depends(current_user),
    registry: ModelRegistry = Depends(get_model_registry),
):
    model = registry.get_model(payload.model_id)
    if not model or not model.available:
        raise HTTPException(400, 'The selected model is not configured or available.')
    now = datetime.now(timezone.utc).isoformat()
    uid = str(user['id'])
    with open_database(DB_PATH) as conn:
        conn.execute('DELETE FROM user_model_preferences WHERE user_id=?', (uid,))
        conn.execute(
            'INSERT INTO user_model_preferences (user_id,model_id,updated_at) VALUES (?,?,?)',
            (uid, model.id, now),
        )
        conn.commit()
    return {'model_id': model.id}
