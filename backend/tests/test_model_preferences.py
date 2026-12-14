from fastapi.testclient import TestClient

from app.main import create_app
from app.routes import auth, models


def test_authenticated_user_can_save_and_retrieve_model_preference(tmp_path, monkeypatch):
    db_path = tmp_path / 'models.sqlite3'
    monkeypatch.setattr(auth, 'DB_PATH', db_path)
    monkeypatch.setattr(models, 'DB_PATH', db_path)

    client = TestClient(create_app())
    signup = client.post('/api/auth/signup', json={
        'name': 'Model User', 'email': 'model@example.com',
        'password': 'modelpassword', 'stage': 'startup'
    })
    assert signup.status_code == 201

    catalog = client.get('/api/models')
    assert catalog.status_code == 200
    available = catalog.json()['models']
    if not available:
        assert client.get('/api/models/preference').status_code == 200
        return

    chosen = available[0]['id']
    saved = client.put('/api/models/preference', json={'model_id': chosen})
    assert saved.status_code == 200
    assert saved.json()['model_id'] == chosen

    retrieved = client.get('/api/models/preference')
    assert retrieved.status_code == 200
    assert retrieved.json()['model_id'] == chosen
