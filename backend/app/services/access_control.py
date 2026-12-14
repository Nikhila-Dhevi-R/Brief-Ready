"""Shared role resolution and access-control helpers for projects and workspaces."""

from typing import Iterable, Optional

from fastapi import HTTPException

ROLE_RANK = {
    "viewer": 1,
    "developer": 2,
    "admin": 3,
    "owner": 4,
}

VALID_WORKSPACE_ROLES = ("owner", "admin", "developer", "viewer")


def normalize_role(raw_role: Optional[str]) -> Optional[str]:
    """Map stored legacy or current role names onto the canonical role set."""
    if not raw_role:
        return None
    role = str(raw_role).strip().lower()
    if role == "reviewer":
        return "owner"
    if role == "member":
        return "developer"
    return role if role in ROLE_RANK else None


def workspace_role(conn, workspace_id: str, user_id: int) -> Optional[str]:
    """Return the user's normalized role in a workspace, or None."""
    row = conn.execute(
        "SELECT role FROM workspace_members WHERE workspace_id=? AND user_id=?",
        (workspace_id, str(user_id)),
    ).fetchone()
    return normalize_role(row["role"]) if row else None


def project_role(conn, project_id: str, user_id: int) -> Optional[str]:
    """Resolve the user's highest effective role across direct and workspace memberships."""
    candidates = []

    direct = conn.execute(
        "SELECT role FROM project_members WHERE project_id=? AND user_id=?",
        (project_id, int(user_id)),
    ).fetchone()
    if direct:
        mapped = normalize_role(direct["role"])
        if mapped:
            candidates.append(mapped)

    workspace_rows = conn.execute(
        "SELECT wm.role FROM project_workspaces pw "
        "JOIN workspace_members wm ON wm.workspace_id = pw.workspace_id "
        "WHERE pw.project_id=? AND wm.user_id=?",
        (project_id, str(user_id)),
    ).fetchall()
    for row in workspace_rows:
        mapped = normalize_role(row["role"])
        if mapped:
            candidates.append(mapped)

    if not candidates:
        return None
    return max(candidates, key=lambda r: ROLE_RANK.get(r, 0))


def require_project_role(conn, project_id: str, user_id: int, allowed: Iterable[str]) -> str:
    """Require that the user holds one of the allowed roles for the project."""
    role = project_role(conn, project_id, user_id)
    if not role or role not in set(allowed):
        raise HTTPException(403, "You do not have permission for this project.")
    return role


def require_workspace_role(conn, workspace_id: str, user_id: int, allowed: Iterable[str]) -> str:
    """Require that the user holds one of the allowed roles for the workspace."""
    role = workspace_role(conn, workspace_id, user_id)
    if not role or role not in set(allowed):
        raise HTTPException(403, "You do not have permission for this workspace.")
    return role
