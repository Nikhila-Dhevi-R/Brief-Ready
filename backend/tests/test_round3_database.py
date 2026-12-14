from pathlib import Path

from app.database import open_database


def test_round3_migration_is_additive_and_idempotent(tmp_path):
    db_path = tmp_path / 'round3.sqlite3'
    with open_database(db_path) as conn:
        conn.execute("INSERT INTO users (name,email,password_hash,stage) VALUES (?,?,?,?)", ('Migration User','migration@example.com','hash','student'))
        conn.commit()

    # A second open applies no destructive changes and preserves the existing user.
    with open_database(db_path) as conn:
        user = conn.execute('SELECT name,email FROM users WHERE email=?', ('migration@example.com',)).fetchone()
        migration = conn.execute("SELECT version FROM schema_migrations WHERE version='001_round3_schema'").fetchone()
        migration_002 = conn.execute("SELECT version FROM schema_migrations WHERE version='002_collaboration_team_codes'").fetchone()
        workspace_table = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='workspaces'").fetchone()
        notification_table = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='notifications'").fetchone()
        inv_cols = {r['name'] for r in conn.execute("PRAGMA table_info(workspace_invitations)").fetchall()}

    assert user['name'] == 'Migration User'
    assert migration is not None
    assert migration_002 is not None
    assert workspace_table is not None
    assert notification_table is not None
    assert {'revoked_at', 'is_team_code', 'max_uses', 'use_count'}.issubset(inv_cols)
