"""Database connection helpers for local SQLite and production PostgreSQL."""

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import sqlite3
from threading import Lock

_postgres_schema_lock = Lock()
_initialized_postgres_urls = set()

from app.config import get_settings
from app.migrations import migrate


class DatabaseConnection:
    """Small connection wrapper that exposes one '?'-style SQL interface."""

    def __init__(self, connection, postgres: bool = False) -> None:
        self.connection = connection
        self.postgres = postgres

    def execute(self, sql: str, params=()):
        if self.postgres:
            sql = sql.replace('?', '%s')
        return self.connection.execute(sql, params)

    def commit(self) -> None:
        self.connection.commit()

    def rollback(self) -> None:
        self.connection.rollback()

    def fetchone(self):
        return self.connection.fetchone()

    def fetchall(self):
        return self.connection.fetchall()

    @property
    def rowcount(self):
        return getattr(self.connection, 'rowcount', 0)

    def close(self) -> None:
        self.connection.close()


@contextmanager
def open_database(sqlite_path: Path) -> Iterator[DatabaseConnection]:
    settings = get_settings()
    database_url = (settings.database_url or '').strip()

    if database_url:
        try:
            import psycopg
            from psycopg.rows import dict_row
        except ImportError as exc:
            raise RuntimeError(
                "PostgreSQL support is not installed. Install psycopg[binary]."
            ) from exc

        if database_url.startswith('postgres://'):
            database_url = 'postgresql://' + database_url[len('postgres://'):]

        raw = psycopg.connect(database_url, row_factory=dict_row)
        conn = DatabaseConnection(raw, postgres=True)
        try:
            with _postgres_schema_lock:
                if database_url not in _initialized_postgres_urls:
                    conn.execute(
                        'CREATE TABLE IF NOT EXISTS users ('
                        'id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL, '
                        'password_hash TEXT NOT NULL, stage TEXT NOT NULL)'
                    )
                    conn.execute(
                        'CREATE UNIQUE INDEX IF NOT EXISTS users_name_nocase_idx '
                        'ON users (LOWER(name))'
                    )
                    conn.execute(
                        'CREATE UNIQUE INDEX IF NOT EXISTS users_email_nocase_idx '
                        'ON users (LOWER(email))'
                    )
                    conn.execute(
                        'CREATE TABLE IF NOT EXISTS sessions ('
                        'token_hash TEXT PRIMARY KEY, user_id BIGINT NOT NULL, expires BIGINT NOT NULL)' 
                    )
                    conn.execute(
                        'CREATE TABLE IF NOT EXISTS projects ('
                        'id TEXT PRIMARY KEY, owner_id BIGINT NOT NULL, title TEXT NOT NULL, '
                        'document_json TEXT NOT NULL, current_version INTEGER NOT NULL DEFAULT 1, '
                        'created_at TEXT NOT NULL, updated_at TEXT NOT NULL)' 
                    )
                    conn.execute(
                        'CREATE TABLE IF NOT EXISTS project_members ('
                        'project_id TEXT NOT NULL, user_id BIGINT NOT NULL, role TEXT NOT NULL, '
                        'created_at TEXT NOT NULL, PRIMARY KEY (project_id, user_id))' 
                    )
                    conn.execute(
                        'CREATE TABLE IF NOT EXISTS project_versions ('
                        'id TEXT PRIMARY KEY, project_id TEXT NOT NULL, version_number INTEGER NOT NULL, '
                        'previous_content TEXT NOT NULL, updated_content TEXT NOT NULL, changed_by TEXT NOT NULL, '
                        'reason TEXT NOT NULL, category TEXT NOT NULL, created_at TEXT NOT NULL)' 
                    )
                    conn.execute(
                        'CREATE INDEX IF NOT EXISTS project_versions_project_idx ON project_versions(project_id, version_number)' 
                    )
                    conn.commit()
                    migrate(conn)
                    _initialized_postgres_urls.add(database_url)
        except Exception:
            conn.close()
            raise
    else:
        raw = sqlite3.connect(sqlite_path, timeout=10)
        raw.row_factory = sqlite3.Row
        conn = DatabaseConnection(raw, postgres=False)
        conn.execute(
            'CREATE TABLE IF NOT EXISTS users ('
            'id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE, '
            'email TEXT NOT NULL COLLATE NOCASE UNIQUE, password_hash TEXT NOT NULL, '
            'stage TEXT NOT NULL)' 
        )
        conn.execute(
            'CREATE TABLE IF NOT EXISTS sessions ('
            'token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires INTEGER NOT NULL)' 
        )
        conn.execute(
            'CREATE TABLE IF NOT EXISTS projects ('
            'id TEXT PRIMARY KEY, owner_id INTEGER NOT NULL, title TEXT NOT NULL, '
            'document_json TEXT NOT NULL, current_version INTEGER NOT NULL DEFAULT 1, '
            'created_at TEXT NOT NULL, updated_at TEXT NOT NULL)' 
        )
        conn.execute(
            'CREATE TABLE IF NOT EXISTS project_members ('
            'project_id TEXT NOT NULL, user_id INTEGER NOT NULL, role TEXT NOT NULL, '
            'created_at TEXT NOT NULL, PRIMARY KEY (project_id, user_id))' 
        )
        conn.execute(
            'CREATE TABLE IF NOT EXISTS project_versions ('
            'id TEXT PRIMARY KEY, project_id TEXT NOT NULL, version_number INTEGER NOT NULL, '
            'previous_content TEXT NOT NULL, updated_content TEXT NOT NULL, changed_by TEXT NOT NULL, '
            'reason TEXT NOT NULL, category TEXT NOT NULL, created_at TEXT NOT NULL)' 
        )
        conn.execute(
            'CREATE INDEX IF NOT EXISTS project_versions_project_idx ON project_versions(project_id, version_number)' 
        )
        conn.commit()
        migrate(conn)

    try:
        yield conn
    finally:
        conn.close()
