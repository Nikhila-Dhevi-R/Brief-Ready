"""Small versioned database migration runner for SQLite and PostgreSQL.

Migrations are additive and never drop existing tables or user/project data.
"""

from pathlib import Path
from typing import Iterable


MIGRATIONS = (
    "001_round3_schema",
    "002_collaboration_team_codes",
)


def _column_exists(conn, table: str, column: str) -> bool:
    if conn.postgres:
        row = conn.execute(
            "SELECT 1 FROM information_schema.columns WHERE table_name=? AND column_name=?",
            (table, column),
        ).fetchone()
        return row is not None
    row = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return any(str(r["name"]) == column for r in row)


def _table_exists(conn, table: str) -> bool:
    if conn.postgres:
        row = conn.execute(
            "SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name=?",
            (table,),
        ).fetchone()
        return row is not None
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,),
    ).fetchone()
    return row is not None


def _add_column(conn, table: str, sql: str) -> None:
    conn.execute(f"ALTER TABLE {table} ADD COLUMN {sql}")


def migrate(conn) -> Iterable[str]:
    """Apply pending additive migrations and return migration names that ran."""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        "version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"
    )

    applied = {r["version"] for r in conn.execute("SELECT version FROM schema_migrations").fetchall()}
    ran = []

    for version in MIGRATIONS:
        if version in applied:
            continue
        if version == "001_round3_schema":
            _migration_001(conn)
        elif version == "002_collaboration_team_codes":
            _migration_002(conn)
        from datetime import datetime, timezone
        conn.execute(
            "INSERT INTO schema_migrations (version, applied_at) VALUES (?,?)",
            (version, datetime.now(timezone.utc).isoformat()),
        )
        ran.append(version)

    conn.commit()
    return ran


def _migration_001(conn) -> None:
    # AI provider/model metadata. Credentials remain exclusively in environment variables.
    conn.execute(
        "CREATE TABLE IF NOT EXISTS ai_providers ("
        "id TEXT PRIMARY KEY, display_name TEXT NOT NULL, credential_env_var TEXT NOT NULL, "
        "available INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS ai_models ("
        "id TEXT PRIMARY KEY, provider_id TEXT NOT NULL, model_identifier TEXT NOT NULL, "
        "display_name TEXT NOT NULL, tier TEXT NOT NULL, speed_tier TEXT NOT NULL, "
        "capability_summary TEXT NOT NULL, input_per_1m_usd REAL, output_per_1m_usd REAL, "
        "supports_json_mode INTEGER NOT NULL DEFAULT 1, available INTEGER NOT NULL DEFAULT 0, "
        "updated_at TEXT NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS user_model_preferences ("
        "user_id TEXT NOT NULL, model_id TEXT NOT NULL, updated_at TEXT NOT NULL, "
        "PRIMARY KEY (user_id, model_id))"
    )

    # Normalized development and approval records, while existing JSON document fields remain compatible.
    conn.execute(
        "CREATE TABLE IF NOT EXISTS development_progress_entries ("
        "id TEXT PRIMARY KEY, project_id TEXT NOT NULL, author_id TEXT NOT NULL, "
        "status TEXT NOT NULL, category TEXT NOT NULL, title TEXT NOT NULL, notes TEXT NOT NULL, "
        "created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS technical_decisions ("
        "id TEXT PRIMARY KEY, project_id TEXT NOT NULL, author_id TEXT NOT NULL, "
        "title TEXT NOT NULL, decision TEXT NOT NULL, rationale TEXT NOT NULL, "
        "created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
    )

    # Collaboration tables. Owner-only approval remains enforced by project/workspace role checks.
    conn.execute(
        "CREATE TABLE IF NOT EXISTS workspaces ("
        "id TEXT PRIMARY KEY, name TEXT NOT NULL, owner_id TEXT NOT NULL, created_at TEXT NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS workspace_members ("
        "workspace_id TEXT NOT NULL, user_id TEXT NOT NULL, role TEXT NOT NULL, "
        "created_at TEXT NOT NULL, PRIMARY KEY (workspace_id, user_id))"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS workspace_invitations ("
        "id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL, email TEXT NOT NULL, role TEXT NOT NULL, "
        "code TEXT UNIQUE NOT NULL, expires_at TEXT NOT NULL, used_at TEXT, "
        "created_by TEXT NOT NULL, created_at TEXT NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS project_workspaces ("
        "project_id TEXT NOT NULL, workspace_id TEXT NOT NULL, "
        "PRIMARY KEY (project_id, workspace_id))"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS discussions ("
        "id TEXT PRIMARY KEY, project_id TEXT NOT NULL, requirement_id TEXT, title TEXT NOT NULL, "
        "resolved INTEGER NOT NULL DEFAULT 0, created_by TEXT NOT NULL, author_id TEXT, "
        "created_at TEXT NOT NULL, resolved_at TEXT)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS discussion_messages ("
        "id TEXT PRIMARY KEY, discussion_id TEXT NOT NULL, parent_id TEXT, body TEXT NOT NULL, "
        "author_id TEXT NOT NULL, author_name TEXT NOT NULL, created_at TEXT NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS proposed_changes ("
        "id TEXT PRIMARY KEY, project_id TEXT NOT NULL, discussion_id TEXT, kind TEXT NOT NULL, "
        "requirement_id TEXT, original_content TEXT, proposed_content TEXT NOT NULL, reason TEXT NOT NULL, "
        "status TEXT NOT NULL DEFAULT 'pending', proposed_by TEXT NOT NULL, proposed_by_id TEXT, "
        "decided_by TEXT, decided_by_id TEXT, decided_at TEXT, created_at TEXT NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS change_approvals ("
        "id TEXT PRIMARY KEY, change_id TEXT NOT NULL, approver_id TEXT NOT NULL, "
        "decision TEXT NOT NULL, reason TEXT NOT NULL, created_at TEXT NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS collaboration_tasks ("
        "id TEXT PRIMARY KEY, project_id TEXT NOT NULL, workspace_id TEXT, title TEXT NOT NULL, "
        "description TEXT NOT NULL, priority TEXT NOT NULL, status TEXT NOT NULL, "
        "assignee_id TEXT, discussion_id TEXT, requirement_id TEXT, due_at TEXT, "
        "created_by TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS notifications ("
        "id TEXT PRIMARY KEY, user_id TEXT NOT NULL, type TEXT NOT NULL, title TEXT NOT NULL, "
        "body TEXT NOT NULL, data_json TEXT NOT NULL DEFAULT '{}', read INTEGER NOT NULL DEFAULT 0, "
        "created_at TEXT NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS activity_history ("
        "id TEXT PRIMARY KEY, project_id TEXT, workspace_id TEXT, actor_id TEXT NOT NULL, "
        "action TEXT NOT NULL, details_json TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL)"
    )

    # Additive compatibility columns for older installations.
    for table, column_sql in (
        ("discussions", "author_id TEXT"),
        ("proposed_changes", "proposed_by_id TEXT"),
        ("proposed_changes", "decided_by_id TEXT"),
    ):
        column = column_sql.split()[0]
        if _table_exists(conn, table) and not _column_exists(conn, table, column):
            _add_column(conn, table, column_sql)

    # Indexes for access, pagination, and audit queries.
    indexes = (
        "CREATE INDEX IF NOT EXISTS idx_project_members_user ON project_members(user_id)",
        "CREATE INDEX IF NOT EXISTS idx_project_versions_project ON project_versions(project_id, version_number)",
        "CREATE INDEX IF NOT EXISTS idx_progress_project ON development_progress_entries(project_id, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_decisions_project ON technical_decisions(project_id, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_workspace_members_user ON workspace_members(user_id)",
        "CREATE INDEX IF NOT EXISTS idx_invitations_code ON workspace_invitations(code)",
        "CREATE INDEX IF NOT EXISTS idx_project_workspaces_project ON project_workspaces(project_id)",
        "CREATE INDEX IF NOT EXISTS idx_discussions_project ON discussions(project_id, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_discussion_messages_discussion ON discussion_messages(discussion_id, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_changes_project ON proposed_changes(project_id, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_tasks_project ON collaboration_tasks(project_id, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_tasks_assignee ON collaboration_tasks(assignee_id, status)",
        "CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(user_id, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_activity_project ON activity_history(project_id, created_at)",
    )
    for index_sql in indexes:
        conn.execute(index_sql)


def _migration_002(conn) -> None:
    # Additive team invitation code columns for shareable codes, revocation, and usage tracking.
    for column_sql in (
        "revoked_at TEXT",
        "is_team_code INTEGER NOT NULL DEFAULT 0",
        "max_uses INTEGER",
        "use_count INTEGER NOT NULL DEFAULT 0",
    ):
        column = column_sql.split()[0]
        if _table_exists(conn, "workspace_invitations") and not _column_exists(conn, "workspace_invitations", column):
            _add_column(conn, "workspace_invitations", column_sql)

    indexes = (
        "CREATE INDEX IF NOT EXISTS idx_invitations_workspace ON workspace_invitations(workspace_id, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_project_workspaces_workspace ON project_workspaces(workspace_id)",
        "CREATE INDEX IF NOT EXISTS idx_workspaces_owner ON workspaces(owner_id)",
    )
    for index_sql in indexes:
        conn.execute(index_sql)
