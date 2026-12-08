import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.routes import auth


def test_signup_login_logout_and_analysis_gate(tmp_path, monkeypatch):
    monkeypatch.setattr(auth, 'DB_PATH', tmp_path / 'auth.sqlite3')
    with TestClient(create_app()) as client:
        assert client.post('/api/analyze', json={'client_request': 'Build a site', 'mode': 'freelancer'}).status_code == 401
        signup = client.post('/api/auth/signup', json={'name': 'Alex', 'email': 'alex@example.com', 'password': 'longpassword123', 'stage': 'student'})
        assert signup.status_code == 201
        assert signup.json()['name'] == 'Alex'
        assert client.get('/api/auth/me').status_code == 200
        assert client.post('/api/auth/logout').status_code == 200
        assert client.get('/api/auth/me').status_code == 401
        assert client.post('/api/auth/login', json={'username': 'Alex', 'password': 'wrong'}).status_code == 401
        assert client.post('/api/auth/login', json={'username': 'alex@example.com', 'password': 'longpassword123'}).status_code == 200
        duplicate = client.post('/api/auth/signup', json={'name': 'Other', 'email': 'ALEX@example.com', 'password': 'longpassword123', 'stage': 'startup'})
        assert duplicate.status_code == 409


def test_database_connection_is_closed_after_request(tmp_path, monkeypatch):
    monkeypatch.setattr(auth, 'DB_PATH', tmp_path / 'auth.sqlite3')
    with TestClient(create_app()) as client:
        assert client.post('/api/auth/signup', json={'name': 'Jamie', 'email': 'jamie@example.com', 'password': 'longpassword123', 'stage': 'startup'}).status_code == 201
    # Windows refuses to rename an open SQLite database.
    (tmp_path / 'auth.sqlite3').rename(tmp_path / 'moved.sqlite3')


def test_signup_rejects_case_insensitive_duplicate_names(tmp_path, monkeypatch):
    monkeypatch.setattr(auth, 'DB_PATH', tmp_path / 'auth.sqlite3')
    with TestClient(create_app()) as client:
        first = client.post('/api/auth/signup', json={
            'name': 'Alex', 'email': 'alex@example.com',
            'password': 'longpassword123', 'stage': 'student',
        })
        duplicate = client.post('/api/auth/signup', json={
            'name': 'aLeX', 'email': 'another@example.com',
            'password': 'longpassword123', 'stage': 'startup',
        })
        assert first.status_code == 201
        assert duplicate.status_code == 409


def test_production_database_requires_database_url(monkeypatch):
    monkeypatch.delenv('DATABASE_URL', raising=False)
    with pytest.raises(RuntimeError, match='DATABASE_URL'):
        auth.initialize_database('production')


def test_login_cookie_is_secure_in_production(tmp_path, monkeypatch):
    monkeypatch.setattr(auth, 'DB_PATH', tmp_path / 'auth.sqlite3')
    monkeypatch.setenv('APP_ENV', 'development')
    with TestClient(create_app()) as client:
        client.post('/api/auth/signup', json={
            'name': 'Taylor', 'email': 'taylor@example.com',
            'password': 'longpassword123', 'stage': 'startup',
        })

        monkeypatch.setenv('APP_ENV', 'production')
        login = client.post('/api/auth/login', json={
            'username': 'Taylor', 'password': 'longpassword123',
        })
        assert login.status_code == 200
        cookie = login.headers['set-cookie'].lower()
        assert 'httponly' in cookie
        assert 'samesite=lax' in cookie
        assert 'secure' in cookie
