"""Local account authentication with hashed passwords and opaque sessions."""
import hashlib
import hmac
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from pydantic import BaseModel, Field, field_validator

DB_PATH = Path(__file__).resolve().parents[2] / 'briefready_auth.sqlite3'
router = APIRouter(prefix='/auth', tags=['Authentication'])
SESSION_SECONDS = 60 * 60 * 24 * 7


@contextmanager
def db():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute('CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE, email TEXT NOT NULL COLLATE NOCASE UNIQUE, password_hash TEXT NOT NULL, stage TEXT NOT NULL)')
    conn.execute('CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires INTEGER NOT NULL)')
    try:
        yield conn
    finally:
        conn.close()


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), 600000).hex()
    return f'{salt}${digest}'


def public_user(row):
    return {'name': row['name'], 'email': row['email'], 'stage': row['stage']}


def issue_session(conn, user_id, response):
    token = secrets.token_urlsafe(32)
    conn.execute('DELETE FROM sessions WHERE expires < ?', (int(time.time()),))
    conn.execute('INSERT INTO sessions VALUES (?, ?, ?)', (hashlib.sha256(token.encode()).hexdigest(), user_id, int(time.time()) + SESSION_SECONDS))
    conn.commit()
    response.set_cookie('briefready_session', token, httponly=True, samesite='lax', max_age=SESSION_SECONDS, path='/')


class Signup(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: str = Field(max_length=254)
    password: str = Field(min_length=8, max_length=256)
    stage: Literal['student', 'startup']

    @field_validator('name', 'email')
    @classmethod
    def clean(cls, value):
        value = value.strip()
        if len(value) < 2:
            raise ValueError('This field is required')
        return value

    @field_validator('email')
    @classmethod
    def valid_email(cls, value):
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', value):
            raise ValueError('Enter a valid email address')
        return value.lower()


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=256)


def current_user(briefready_session: str | None = Cookie(default=None)):
    if not briefready_session:
        raise HTTPException(401, 'Please sign in to continue.')
    with db() as conn:
        row = conn.execute('SELECT users.* FROM users JOIN sessions ON users.id = sessions.user_id WHERE sessions.token_hash = ? AND sessions.expires > ?', (hashlib.sha256(briefready_session.encode()).hexdigest(), int(time.time()))).fetchone()
    if not row:
        raise HTTPException(401, 'Your session has expired. Please sign in again.')
    return public_user(row)


@router.post('/signup', status_code=201)
def signup(payload: Signup, response: Response):
    with db() as conn:
        try:
            cursor = conn.execute('INSERT INTO users (name,email,password_hash,stage) VALUES (?,?,?,?)', (payload.name, payload.email, password_hash(payload.password), payload.stage))
            issue_session(conn, cursor.lastrowid, response)
        except sqlite3.IntegrityError as exc:
            raise HTTPException(409, 'That name or email is already in use.') from exc
    return {'name': payload.name, 'email': payload.email, 'stage': payload.stage}


@router.post('/login')
def login(payload: Login, response: Response):
    with db() as conn:
        row = conn.execute('SELECT * FROM users WHERE name = ? OR email = ?', (payload.username.strip(), payload.username.strip())).fetchone()
        stored = row['password_hash'] if row else password_hash('dummy-password')
        candidate = password_hash(payload.password, stored.split('$')[0])
        if not row or not hmac.compare_digest(stored, candidate):
            raise HTTPException(401, 'Incorrect name/email or password.')
        issue_session(conn, row['id'], response)
        return public_user(row)


@router.get('/me')
def me(user=Depends(current_user)):
    return user


@router.post('/logout')
def logout(response: Response, briefready_session: str | None = Cookie(default=None)):
    if briefready_session:
        with db() as conn:
            conn.execute('DELETE FROM sessions WHERE token_hash = ?', (hashlib.sha256(briefready_session.encode()).hexdigest(),))
            conn.commit()
    response.delete_cookie('briefready_session', path='/')
    return {'ok': True}
