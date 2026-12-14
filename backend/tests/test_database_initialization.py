from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor
import threading

import psycopg
import pytest
from app import database

class FakeConnection:
    def __init__(self):
        self.statements = []
        self.closed = False
    def execute(self, sql, params=()):
        self.statements.append(sql)
    def commit(self):
        pass
    def close(self):
        self.closed = True

def setup_database(monkeypatch):
    connections = []
    monkeypatch.setattr(database, '_initialized_postgres_urls', set())
    monkeypatch.setattr(database, 'get_settings', lambda: SimpleNamespace(database_url='postgresql://example/test'))
    def connect(*args, **kwargs):
        conn = FakeConnection()
        connections.append(conn)
        return conn
    monkeypatch.setattr(psycopg, 'connect', connect)
    return connections

def test_postgres_initializes_once_for_concurrent_connections(monkeypatch, tmp_path):
    connections = setup_database(monkeypatch)
    migrations = []
    monkeypatch.setattr(database, 'migrate', lambda conn: migrations.append(conn))
    barrier = threading.Barrier(4)
    def request():
        barrier.wait()
        with database.open_database(tmp_path / 'unused') as conn:
            conn.execute('SELECT 1')
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda _: request(), range(4)))
    assert len(migrations) == 1
    assert sum(any('CREATE TABLE' in sql for sql in c.statements) for c in connections) == 1
    assert all(c.closed for c in connections)

def test_failed_postgres_migration_is_retried(monkeypatch, tmp_path):
    connections = setup_database(monkeypatch)
    attempts = []
    def migrate(conn):
        attempts.append(conn)
        if len(attempts) == 1:
            raise RuntimeError('migration failed')
    monkeypatch.setattr(database, 'migrate', migrate)
    with pytest.raises(RuntimeError):
        with database.open_database(tmp_path / 'unused'):
            pass
    with database.open_database(tmp_path / 'unused'):
        pass
    assert len(attempts) == 2
    assert all(c.closed for c in connections)
