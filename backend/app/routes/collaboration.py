"""Team workspaces, secure invitation codes, role management, discussions, decisions, tasks, and notifications."""

import json
import re
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.database import open_database
from app.routes.auth import current_user
from app.services.access_control import (
    project_role,
    require_project_role,
    require_workspace_role,
    workspace_role,
)

DB_PATH = Path(__file__).resolve().parents[2] / 'briefready_auth.sqlite3'
router = APIRouter(prefix='/collaboration', tags=['Collaboration'])


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def uid(user: dict) -> int:
    if user.get('id') is None:
        raise HTTPException(401, 'Valid authenticated account required.')
    return int(user['id'])


def ensure_schema(conn) -> None:
    conn.execute('CREATE TABLE IF NOT EXISTS workspaces (id TEXT PRIMARY KEY,name TEXT NOT NULL,owner_id TEXT NOT NULL,created_at TEXT NOT NULL)')
    conn.execute('CREATE TABLE IF NOT EXISTS workspace_members (workspace_id TEXT NOT NULL,user_id TEXT NOT NULL,role TEXT NOT NULL,created_at TEXT NOT NULL,PRIMARY KEY(workspace_id,user_id))')
    conn.execute('CREATE TABLE IF NOT EXISTS workspace_invitations (id TEXT PRIMARY KEY,workspace_id TEXT NOT NULL,email TEXT NOT NULL,role TEXT NOT NULL,code TEXT UNIQUE NOT NULL,expires_at TEXT NOT NULL,used_at TEXT,created_by TEXT NOT NULL,created_at TEXT NOT NULL,revoked_at TEXT,is_team_code INTEGER NOT NULL DEFAULT 0,max_uses INTEGER,use_count INTEGER NOT NULL DEFAULT 0)')
    conn.execute('CREATE TABLE IF NOT EXISTS project_workspaces (project_id TEXT NOT NULL,workspace_id TEXT NOT NULL,PRIMARY KEY(project_id,workspace_id))')
    conn.execute('CREATE TABLE IF NOT EXISTS discussions (id TEXT PRIMARY KEY,project_id TEXT NOT NULL,requirement_id TEXT,title TEXT NOT NULL,resolved INTEGER NOT NULL DEFAULT 0,created_by TEXT NOT NULL,created_at TEXT NOT NULL,resolved_at TEXT)')
    conn.execute('CREATE TABLE IF NOT EXISTS discussion_messages (id TEXT PRIMARY KEY,discussion_id TEXT NOT NULL,parent_id TEXT,body TEXT NOT NULL,author_id TEXT NOT NULL,author_name TEXT NOT NULL,created_at TEXT NOT NULL)')
    conn.execute('CREATE TABLE IF NOT EXISTS proposed_changes (id TEXT PRIMARY KEY,project_id TEXT NOT NULL,discussion_id TEXT,kind TEXT NOT NULL,requirement_id TEXT,original_content TEXT,proposed_content TEXT NOT NULL,reason TEXT NOT NULL,status TEXT NOT NULL DEFAULT \'pending\',proposed_by TEXT NOT NULL,decided_by TEXT,decided_at TEXT,created_at TEXT NOT NULL)')
    conn.execute('CREATE TABLE IF NOT EXISTS collaboration_tasks (id TEXT PRIMARY KEY,project_id TEXT NOT NULL,workspace_id TEXT,title TEXT NOT NULL,description TEXT NOT NULL,priority TEXT NOT NULL,status TEXT NOT NULL,assignee_id TEXT,discussion_id TEXT,requirement_id TEXT,due_at TEXT,created_by TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL)')
    conn.execute('CREATE TABLE IF NOT EXISTS notifications (id TEXT PRIMARY KEY,user_id TEXT NOT NULL,type TEXT NOT NULL,title TEXT NOT NULL,body TEXT NOT NULL,data_json TEXT NOT NULL DEFAULT \'{}\',read INTEGER NOT NULL DEFAULT 0,created_at TEXT NOT NULL)')
    conn.commit()


def notify(conn, user_id, type_, title, body, data=None) -> None:
    conn.execute(
        'INSERT INTO notifications (id,user_id,type,title,body,data_json,read,created_at) VALUES (?,?,?,?,?,?,0,?)',
        (f"notice_{secrets.token_urlsafe(10)}", str(user_id), type_, title, body, json.dumps(data or {}), now_iso()),
    )


def record_activity(conn, actor_id: int, action: str, details: dict, project_id: Optional[str] = None, workspace_id: Optional[str] = None) -> None:
    conn.execute(
        'INSERT INTO activity_history (id,project_id,workspace_id,actor_id,action,details_json,created_at) VALUES (?,?,?,?,?,?,?)',
        (f"act_{secrets.token_urlsafe(10)}", project_id, workspace_id, str(actor_id), action, json.dumps(details), now_iso()),
    )


def _generate_team_code() -> str:
    return f"BR-{secrets.token_urlsafe(12)}"


class CreateWorkspace(BaseModel):
    name: str = Field(min_length=2, max_length=120)


@router.post('/workspaces')
def create_workspace(payload: CreateWorkspace, user=Depends(current_user)):
    user_id = uid(user)
    created = now_iso()
    workspace_id = f"ws_{secrets.token_urlsafe(12)}"
    with open_database(DB_PATH) as conn:
        ensure_schema(conn)
        conn.execute(
            'INSERT INTO workspaces (id,name,owner_id,created_at) VALUES (?,?,?,?)',
            (workspace_id, payload.name.strip(), str(user_id), created),
        )
        conn.execute(
            'INSERT INTO workspace_members (workspace_id,user_id,role,created_at) VALUES (?,?,?,?)',
            (workspace_id, str(user_id), 'owner', created),
        )
        record_activity(conn, user_id, 'workspace_created', {'name': payload.name.strip()}, workspace_id=workspace_id)
        conn.commit()
    return {'id': workspace_id, 'name': payload.name.strip(), 'owner_id': str(user_id), 'role': 'owner', 'created_at': created}


@router.get('/workspaces')
def list_workspaces(user=Depends(current_user), skip: int = Query(0, ge=0), limit: int = Query(100, le=100)):
    user_id = uid(user)
    with open_database(DB_PATH) as conn:
        ensure_schema(conn)
        rows = conn.execute(
            'SELECT w.*,wm.role FROM workspaces w '
            'JOIN workspace_members wm ON wm.workspace_id=w.id '
            'WHERE wm.user_id=? ORDER BY w.created_at DESC LIMIT ? OFFSET ?',
            (str(user_id), limit, skip),
        ).fetchall()
        workspaces = []
        for row in rows:
            item = dict(row)
            linked = conn.execute(
                'SELECT project_id FROM project_workspaces WHERE workspace_id=?',
                (row['id'],),
            ).fetchall()
            item['project_ids'] = [link['project_id'] for link in linked]
            workspaces.append(item)
    return {'workspaces': workspaces}


class InviteMember(BaseModel):
    email: Optional[str] = Field(default=None, max_length=254)
    role: Literal['admin', 'developer', 'viewer'] = 'developer'
    expires_in_days: int = Field(default=7, ge=1, le=30)


@router.post('/workspaces/{workspace_id}/invitations')
def create_invitation(workspace_id: str, payload: InviteMember, user=Depends(current_user)):
    user_id = uid(user)
    with open_database(DB_PATH) as conn:
        ensure_schema(conn)
        workspace = conn.execute('SELECT id,name FROM workspaces WHERE id=?', (workspace_id,)).fetchone()
        if not workspace:
            raise HTTPException(404, 'Workspace not found.')
        require_workspace_role(conn, workspace_id, user_id, ('owner',))

        normalized_email = (payload.email or '').strip().lower()
        if normalized_email and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', normalized_email):
            raise HTTPException(422, 'Enter a valid email address or leave email blank for a team code.')

        is_team_code = 0 if normalized_email else 1
        max_uses = 1 if normalized_email else None
        code = _generate_team_code()
        expires = (datetime.now(timezone.utc) + timedelta(days=payload.expires_in_days)).isoformat()
        created = now_iso()
        invitation_id = f"invite_{secrets.token_urlsafe(10)}"

        conn.execute(
            'INSERT INTO workspace_invitations '
            '(id,workspace_id,email,role,code,expires_at,used_at,created_by,created_at,revoked_at,is_team_code,max_uses,use_count) '
            'VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (
                invitation_id, workspace_id, normalized_email, payload.role, code,
                expires, None, str(user_id), created, None, is_team_code, max_uses, 0,
            ),
        )
        if normalized_email:
            target = conn.execute('SELECT id FROM users WHERE LOWER(email)=LOWER(?)', (normalized_email,)).fetchone()
            if target:
                notify(
                    conn,
                    target['id'],
                    'workspace_invitation',
                    'Workspace invitation',
                    f'You were invited to "{workspace["name"]}" as {payload.role}.',
                    {'workspace_id': workspace_id, 'invitation_id': invitation_id, 'code': code},
                )
        record_activity(
            conn,
            user_id,
            'invitation_created',
            {'invitation_id': invitation_id, 'role': payload.role, 'is_team_code': bool(is_team_code)},
            workspace_id=workspace_id,
        )
        conn.commit()
    return {
        'invitation_id': invitation_id,
        'workspace_id': workspace_id,
        'code': code,
        'expires_at': expires,
        'email': normalized_email,
        'role': payload.role,
        'is_team_code': bool(is_team_code),
    }


def _invitation_status(row) -> str:
    if row['revoked_at']:
        return 'revoked'
    if datetime.fromisoformat(row['expires_at']) < datetime.now(timezone.utc):
        return 'expired'
    if not row['is_team_code'] and row['used_at']:
        return 'used'
    if row['max_uses'] is not None and int(row['use_count'] or 0) >= int(row['max_uses']):
        return 'used'
    return 'active'


@router.get('/workspaces/{workspace_id}/invitations')
def list_invitations(workspace_id: str, user=Depends(current_user)):
    user_id = uid(user)
    with open_database(DB_PATH) as conn:
        ensure_schema(conn)
        workspace = conn.execute('SELECT id FROM workspaces WHERE id=?', (workspace_id,)).fetchone()
        if not workspace:
            raise HTTPException(404, 'Workspace not found.')
        require_workspace_role(conn, workspace_id, user_id, ('owner',))
        rows = conn.execute(
            'SELECT id,workspace_id,email,role,code,expires_at,used_at,revoked_at,is_team_code,max_uses,use_count,created_at '
            'FROM workspace_invitations WHERE workspace_id=? ORDER BY created_at DESC LIMIT 50',
            (workspace_id,),
        ).fetchall()
        invitations = []
        for row in rows:
            item = dict(row)
            item['is_team_code'] = bool(item.get('is_team_code'))
            item['status'] = _invitation_status(row)
            invitations.append(item)
    return {'invitations': invitations}


@router.post('/workspaces/{workspace_id}/invitations/{invitation_id}/revoke')
@router.delete('/workspaces/{workspace_id}/invitations/{invitation_id}')
def revoke_invitation(workspace_id: str, invitation_id: str, user=Depends(current_user)):
    user_id = uid(user)
    with open_database(DB_PATH) as conn:
        ensure_schema(conn)
        require_workspace_role(conn, workspace_id, user_id, ('owner',))
        revoked = now_iso()
        result = conn.execute(
            'UPDATE workspace_invitations SET revoked_at=? WHERE id=? AND workspace_id=? AND revoked_at IS NULL',
            (revoked, invitation_id, workspace_id),
        )
        if result.rowcount == 0:
            existing = conn.execute(
                'SELECT id,revoked_at FROM workspace_invitations WHERE id=? AND workspace_id=?',
                (invitation_id, workspace_id),
            ).fetchone()
            if not existing:
                raise HTTPException(404, 'Invitation code not found.')
            revoked = existing['revoked_at']
        record_activity(
            conn,
            user_id,
            'invitation_revoked',
            {'invitation_id': invitation_id},
            workspace_id=workspace_id,
        )
        conn.commit()
    return {'ok': True, 'invitation_id': invitation_id, 'revoked_at': revoked}


def _accept_invitation_code(conn, raw_code: str, user: dict) -> dict:
    user_id = uid(user)
    code = (raw_code or '').strip()
    if not code:
        raise HTTPException(400, 'Please enter a valid team invitation code.')

    invitation = conn.execute('SELECT * FROM workspace_invitations WHERE code=?', (code,)).fetchone()
    if not invitation:
        raise HTTPException(404, 'Invitation code is invalid or was not found.')
    if invitation['revoked_at']:
        raise HTTPException(410, 'This invitation code has been revoked.')
    if datetime.fromisoformat(invitation['expires_at']) < datetime.now(timezone.utc):
        raise HTTPException(410, 'This invitation code has expired.')

    is_team_code = bool(invitation['is_team_code']) or not str(invitation['email'] or '').strip()
    if not is_team_code:
        if invitation['used_at']:
            raise HTTPException(409, 'This invitation has already been used.')
        account = conn.execute('SELECT id,email FROM users WHERE id=?', (user_id,)).fetchone()
        if not account or str(account['email']).lower() != str(invitation['email']).lower():
            raise HTTPException(403, 'This invitation belongs to a different account.')

    if invitation['max_uses'] is not None and int(invitation['use_count'] or 0) >= int(invitation['max_uses']):
        raise HTTPException(409, 'This invitation code has reached its usage limit.')

    workspace = conn.execute('SELECT id,name,owner_id FROM workspaces WHERE id=?', (invitation['workspace_id'],)).fetchone()
    if not workspace:
        raise HTTPException(404, 'The workspace for this invitation no longer exists.')

    existing_role = workspace_role(conn, invitation['workspace_id'], user_id)
    if existing_role:
        raise HTTPException(409, 'You are already a member of this workspace.')

    joined_at = now_iso()
    conn.execute(
        'INSERT INTO workspace_members (workspace_id,user_id,role,created_at) VALUES (?,?,?,?)',
        (invitation['workspace_id'], str(user_id), invitation['role'], joined_at),
    )
    if not is_team_code:
        conn.execute(
            'UPDATE workspace_invitations SET used_at=?, use_count = COALESCE(use_count, 0) + 1 WHERE id=?',
            (joined_at, invitation['id']),
        )
    else:
        conn.execute(
            'UPDATE workspace_invitations SET use_count = COALESCE(use_count, 0) + 1 WHERE id=?',
            (invitation['id'],),
        )

    if str(workspace['owner_id']) != str(user_id):
        notify(
            conn,
            workspace['owner_id'],
            'member_joined',
            'Teammate joined workspace',
            f"{user['name']} joined \"{workspace['name']}\" as {invitation['role']}.",
            {'workspace_id': workspace['id'], 'user_id': user_id, 'role': invitation['role']},
        )

    record_activity(
        conn,
        user_id,
        'member_joined',
        {'invitation_id': invitation['id'], 'role': invitation['role']},
        workspace_id=workspace['id'],
    )
    linked_projects = conn.execute(
        'SELECT p.id, p.title FROM project_workspaces pw JOIN projects p ON p.id = pw.project_id WHERE pw.workspace_id=? ORDER BY p.updated_at DESC',
        (workspace['id'],),
    ).fetchall()
    conn.commit()

    return {
        'ok': True,
        'workspace_id': workspace['id'],
        'workspace_name': workspace['name'],
        'role': invitation['role'],
        'projects': [dict(p) for p in linked_projects],
    }


@router.post('/invitations/{code}/accept')
def accept_invitation(code: str, user=Depends(current_user)):
    with open_database(DB_PATH) as conn:
        ensure_schema(conn)
        return _accept_invitation_code(conn, code, user)


class JoinByCodeRequest(BaseModel):
    code: str = Field(min_length=1, max_length=200)


@router.post('/join')
def join_workspace_by_code(payload: JoinByCodeRequest, user=Depends(current_user)):
    with open_database(DB_PATH) as conn:
        ensure_schema(conn)
        return _accept_invitation_code(conn, payload.code, user)


@router.get('/workspaces/{workspace_id}/members')
def workspace_members(workspace_id: str, user=Depends(current_user)):
    user_id = uid(user)
    with open_database(DB_PATH) as conn:
        ensure_schema(conn)
        role = workspace_role(conn, workspace_id, user_id)
        if not role:
            raise HTTPException(403, 'You are not a member of this workspace.')
        rows = conn.execute(
            'SELECT wm.role,wm.created_at,u.id,u.name,u.email '
            'FROM workspace_members wm JOIN users u ON CAST(u.id AS TEXT)=wm.user_id '
            'WHERE wm.workspace_id=? ORDER BY wm.created_at',
            (workspace_id,),
        ).fetchall()
    return {'members': [dict(row) for row in rows]}


class UpdateMemberRoleRequest(BaseModel):
    role: Literal['owner', 'admin', 'developer', 'viewer']


@router.patch('/workspaces/{workspace_id}/members/{member_user_id}')
def update_workspace_member_role(workspace_id: str, member_user_id: int, payload: UpdateMemberRoleRequest, user=Depends(current_user)):
    user_id = uid(user)
    with open_database(DB_PATH) as conn:
        ensure_schema(conn)
        require_workspace_role(conn, workspace_id, user_id, ('owner',))
        target = conn.execute(
            'SELECT wm.role, u.name FROM workspace_members wm '
            'JOIN users u ON CAST(u.id AS TEXT)=wm.user_id '
            'WHERE wm.workspace_id=? AND wm.user_id=?',
            (workspace_id, str(member_user_id)),
        ).fetchone()
        if not target:
            raise HTTPException(404, 'Workspace member not found.')

        if member_user_id == user_id and payload.role != 'owner':
            owner_count_row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM workspace_members WHERE workspace_id=? AND role='owner'",
                (workspace_id,),
            ).fetchone()
            if int(owner_count_row['cnt']) <= 1:
                raise HTTPException(
                    400,
                    'You cannot remove your own ownership without transferring ownership to another member first.',
                )

        if payload.role == 'owner' and member_user_id != user_id:
            conn.execute(
                'UPDATE workspace_members SET role=? WHERE workspace_id=? AND user_id=?',
                ('owner', workspace_id, str(member_user_id)),
            )
            conn.execute(
                'UPDATE workspace_members SET role=? WHERE workspace_id=? AND user_id=?',
                ('admin', workspace_id, str(user_id)),
            )
            conn.execute(
                'UPDATE workspaces SET owner_id=? WHERE id=?',
                (str(member_user_id), workspace_id),
            )
        else:
            conn.execute(
                'UPDATE workspace_members SET role=? WHERE workspace_id=? AND user_id=?',
                (payload.role, workspace_id, str(member_user_id)),
            )

        if member_user_id != user_id:
            notify(
                conn,
                member_user_id,
                'role_updated',
                'Workspace role updated',
                f"Your role was updated to {payload.role} by {user['name']}.",
                {'workspace_id': workspace_id, 'role': payload.role},
            )
        record_activity(
            conn,
            user_id,
            'member_role_updated',
            {'target_user_id': member_user_id, 'previous_role': target['role'], 'new_role': payload.role},
            workspace_id=workspace_id,
        )
        conn.commit()
    return {'ok': True, 'user_id': member_user_id, 'role': payload.role}


@router.delete('/workspaces/{workspace_id}/members/{member_user_id}')
def remove_workspace_member(workspace_id: str, member_user_id: int, user=Depends(current_user)):
    user_id = uid(user)
    with open_database(DB_PATH) as conn:
        ensure_schema(conn)
        require_workspace_role(conn, workspace_id, user_id, ('owner',))
        if member_user_id == user_id:
            owner_count_row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM workspace_members WHERE workspace_id=? AND role='owner'",
                (workspace_id,),
            ).fetchone()
            if int(owner_count_row['cnt']) <= 1:
                raise HTTPException(
                    400,
                    'You cannot remove yourself as workspace owner without transferring ownership first.',
                )
        result = conn.execute(
            'DELETE FROM workspace_members WHERE workspace_id=? AND user_id=?',
            (workspace_id, str(member_user_id)),
        )
        if result.rowcount == 0:
            raise HTTPException(404, 'Workspace member not found.')
        record_activity(
            conn,
            user_id,
            'member_removed',
            {'target_user_id': member_user_id},
            workspace_id=workspace_id,
        )
        conn.commit()
    return {'ok': True}


class AddProject(BaseModel):
    project_id: str = Field(min_length=1, max_length=100)


@router.post('/workspaces/{workspace_id}/projects')
def add_project(workspace_id: str, payload: AddProject, user=Depends(current_user)):
    user_id = uid(user)
    with open_database(DB_PATH) as conn:
        ensure_schema(conn)
        role = workspace_role(conn, workspace_id, user_id)
        if role not in ('owner', 'admin', 'developer'):
            raise HTTPException(403, 'You cannot add projects to this workspace.')
        project = conn.execute('SELECT id FROM projects WHERE id=?', (payload.project_id,)).fetchone()
        if not project:
            raise HTTPException(404, 'Project not found.')
        if project_role(conn, payload.project_id, user_id) not in ('owner', 'admin', 'developer'):
            raise HTTPException(403, 'You do not have project access.')
        existing = conn.execute(
            'SELECT 1 FROM project_workspaces WHERE project_id=? AND workspace_id=?',
            (payload.project_id, workspace_id),
        ).fetchone()
        if existing:
            return {'ok': True, 'already_linked': True}
        conn.execute('INSERT INTO project_workspaces (project_id,workspace_id) VALUES (?,?)', (payload.project_id, workspace_id))
        record_activity(
            conn,
            user_id,
            'project_linked',
            {'project_id': payload.project_id},
            project_id=payload.project_id,
            workspace_id=workspace_id,
        )
        conn.commit()
    return {'ok': True}


class DiscussionCreate(BaseModel):
    title: str = Field(min_length=2, max_length=300)
    requirement_id: Optional[str] = None
    body: str = Field(min_length=1, max_length=5000)


@router.get('/projects/{project_id}/discussions')
def list_discussions(project_id: str, page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=100), user=Depends(current_user)):
    user_id = uid(user)
    with open_database(DB_PATH) as conn:
        ensure_schema(conn)
        require_project_role(conn, project_id, user_id, ('owner', 'admin', 'developer', 'viewer'))
        threads = conn.execute(
            'SELECT * FROM discussions WHERE project_id=? ORDER BY created_at DESC LIMIT ? OFFSET ?',
            (project_id, limit, (page - 1) * limit),
        ).fetchall()
        result = []
        for thread in threads:
            messages = conn.execute(
                'SELECT * FROM discussion_messages WHERE discussion_id=? ORDER BY created_at',
                (thread['id'],),
            ).fetchall()
            item = dict(thread)
            item['messages'] = [dict(message) for message in messages]
            result.append(item)
    return {'discussions': result}


@router.post('/projects/{project_id}/discussions')
def create_discussion(project_id: str, payload: DiscussionCreate, user=Depends(current_user)):
    user_id = uid(user)
    with open_database(DB_PATH) as conn:
        ensure_schema(conn)
        require_project_role(conn, project_id, user_id, ('owner', 'admin', 'developer'))
        discussion_id = f"discussion_{secrets.token_urlsafe(10)}"
        created = now_iso()
        conn.execute(
            'INSERT INTO discussions (id,project_id,requirement_id,title,resolved,created_by,created_at,resolved_at) VALUES (?,?,?,?,0,?,?,NULL)',
            (discussion_id, project_id, payload.requirement_id, payload.title, user['name'], created),
        )
        conn.execute(
            'INSERT INTO discussion_messages (id,discussion_id,parent_id,body,author_id,author_name,created_at) VALUES (?,?,?,?,?,?,?)',
            (f"message_{secrets.token_urlsafe(10)}", discussion_id, None, payload.body, str(user_id), user['name'], created),
        )
        conn.commit()
    return {'id': discussion_id}


class MessageCreate(BaseModel):
    body: str = Field(min_length=1, max_length=5000)
    parent_id: Optional[str] = None


@router.post('/discussions/{discussion_id}/messages')
def add_message(discussion_id: str, payload: MessageCreate, user=Depends(current_user)):
    user_id = uid(user)
    with open_database(DB_PATH) as conn:
        ensure_schema(conn)
        thread = conn.execute('SELECT * FROM discussions WHERE id=?', (discussion_id,)).fetchone()
        if not thread:
            raise HTTPException(404, 'Discussion not found.')
        require_project_role(conn, thread['project_id'], user_id, ('owner', 'admin', 'developer'))
        message_id = f"message_{secrets.token_urlsafe(10)}"
        created = now_iso()
        conn.execute(
            'INSERT INTO discussion_messages (id,discussion_id,parent_id,body,author_id,author_name,created_at) VALUES (?,?,?,?,?,?,?)',
            (message_id, discussion_id, payload.parent_id, payload.body, str(user_id), user['name'], created),
        )
        participants = conn.execute(
            'SELECT DISTINCT author_id FROM discussion_messages WHERE discussion_id=?',
            (discussion_id,),
        ).fetchall()
        for participant in participants:
            if participant['author_id'] != str(user_id):
                notify(
                    conn,
                    participant['author_id'],
                    'discussion_reply',
                    'New discussion reply',
                    f'{user["name"]} replied: {payload.body[:120]}',
                    {'project_id': thread['project_id'], 'discussion_id': discussion_id},
                )
        conn.commit()
    return {'id': message_id, 'author': user['name'], 'created_at': created}


@router.post('/discussions/{discussion_id}/resolve')
def resolve_discussion(discussion_id: str, user=Depends(current_user)):
    user_id = uid(user)
    with open_database(DB_PATH) as conn:
        ensure_schema(conn)
        thread = conn.execute('SELECT * FROM discussions WHERE id=?', (discussion_id,)).fetchone()
        if not thread:
            raise HTTPException(404, 'Discussion not found.')
        require_project_role(conn, thread['project_id'], user_id, ('owner', 'admin', 'developer'))
        conn.execute('UPDATE discussions SET resolved=1,resolved_at=? WHERE id=?', (now_iso(), discussion_id))
        conn.commit()
    return {'ok': True}


class ConvertDiscussion(BaseModel):
    kind: Literal['proposed_requirement', 'team_decision', 'development_task', 'client_clarification', 'technical_decision', 'pending_issue']
    proposed_content: str = Field(min_length=2, max_length=5000)
    reason: str = Field(min_length=2, max_length=1000)
    requirement_id: Optional[str] = None
    original_content: Optional[str] = None


@router.post('/discussions/{discussion_id}/convert')
def convert_discussion(discussion_id: str, payload: ConvertDiscussion, user=Depends(current_user)):
    user_id = uid(user)
    with open_database(DB_PATH) as conn:
        ensure_schema(conn)
        thread = conn.execute('SELECT * FROM discussions WHERE id=?', (discussion_id,)).fetchone()
        if not thread:
            raise HTTPException(404, 'Discussion not found.')
        require_project_role(conn, thread['project_id'], user_id, ('owner', 'admin', 'developer'))
        change_id = f"change_{secrets.token_urlsafe(10)}"
        created = now_iso()
        conn.execute(
            'INSERT INTO proposed_changes (id,project_id,discussion_id,kind,requirement_id,original_content,proposed_content,reason,status,proposed_by,decided_by,decided_at,created_at) '
            'VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (change_id, thread['project_id'], discussion_id, payload.kind, payload.requirement_id, payload.original_content,
             payload.proposed_content, payload.reason, 'pending', user['name'], None, None, created),
        )
        if payload.kind == 'development_task':
            ws_link = conn.execute('SELECT workspace_id FROM project_workspaces WHERE project_id=? LIMIT 1', (thread['project_id'],)).fetchone()
            task_id = f"task_{secrets.token_urlsafe(10)}"
            conn.execute(
                'INSERT INTO collaboration_tasks (id,project_id,workspace_id,title,description,priority,status,assignee_id,discussion_id,requirement_id,due_at,created_by,created_at,updated_at) '
                'VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (task_id, thread['project_id'], ws_link['workspace_id'] if ws_link else None,
                 payload.proposed_content, payload.reason, 'medium', 'Not Started', None,
                 discussion_id, payload.requirement_id, None, user['name'], created, created),
            )

        notified = set()
        direct = conn.execute('SELECT user_id,role FROM project_members WHERE project_id=?', (thread['project_id'],)).fetchall()
        for member in direct:
            if member['role'] in ('owner', 'reviewer') and str(member['user_id']) != str(user_id):
                notified.add(str(member['user_id']))
        ws_owners = conn.execute(
            "SELECT wm.user_id FROM project_workspaces pw JOIN workspace_members wm ON wm.workspace_id=pw.workspace_id "
            "WHERE pw.project_id=? AND wm.role IN ('owner', 'admin')",
            (thread['project_id'],),
        ).fetchall()
        for member in ws_owners:
            if str(member['user_id']) != str(user_id):
                notified.add(str(member['user_id']))
        for target_uid in notified:
            notify(
                conn,
                target_uid,
                'approval_request',
                'Requirement approval request',
                f'{user["name"]} proposed: {payload.proposed_content[:120]}',
                {'project_id': thread['project_id'], 'change_id': change_id},
            )
        conn.commit()
    return {'id': change_id, 'status': 'pending'}


@router.post('/changes/{change_id}/{decision}')
def decide_change(change_id: str, decision: Literal['approve', 'reject'], user=Depends(current_user)):
    user_id = uid(user)
    with open_database(DB_PATH) as conn:
        ensure_schema(conn)
        change = conn.execute('SELECT * FROM proposed_changes WHERE id=?', (change_id,)).fetchone()
        if not change:
            raise HTTPException(404, 'Proposed change not found.')
        require_project_role(conn, change['project_id'], user_id, ('owner',))
        if change['status'] != 'pending':
            raise HTTPException(409, 'This change was already decided.')
        status = 'approved' if decision == 'approve' else 'rejected'
        decided = now_iso()
        conn.execute(
            'UPDATE proposed_changes SET status=?,decided_by=?,decided_at=? WHERE id=?',
            (status, user['name'], decided, change_id),
        )
        if status == 'approved' and change['kind'] in ('proposed_requirement', 'technical_decision', 'team_decision'):
            row = conn.execute('SELECT document_json,current_version,title FROM projects WHERE id=?', (change['project_id'],)).fetchone()
            document = json.loads(row['document_json'])
            if change['kind'] == 'proposed_requirement':
                document.setdefault('confirmedRequirements', []).append(change['proposed_content'])
                version_category = 'Requirement Amendment'
            else:
                document.setdefault('technicalDecisions', []).append({
                    'id': change_id,
                    'title': change['proposed_content'],
                    'notes': change['reason'],
                    'author': user['name'],
                    'timestamp': decided,
                })
                conn.execute(
                    'INSERT INTO technical_decisions (id,project_id,author_id,title,decision,rationale,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?)',
                    (change_id, change['project_id'], str(user_id), change['proposed_content'][:200], change['proposed_content'], change['reason'], decided, decided),
                )
                version_category = 'Technical Decision'
            previous = row['document_json']
            updated = json.dumps(document)
            next_version = int(row['current_version']) + 1
            conn.execute('UPDATE projects SET document_json=?,current_version=?,updated_at=? WHERE id=?', (updated, next_version, decided, change['project_id']))
            conn.execute(
                'INSERT INTO project_versions (id,project_id,version_number,previous_content,updated_content,changed_by,reason,category,created_at) VALUES (?,?,?,?,?,?,?,?,?)',
                (f'ver_{secrets.token_urlsafe(12)}', change['project_id'], next_version, previous, updated, user['name'], change['reason'], version_category, decided),
            )
        proposed = conn.execute('SELECT proposed_by FROM proposed_changes WHERE id=?', (change_id,)).fetchone()
        proposer = conn.execute('SELECT id FROM users WHERE name=?', (proposed['proposed_by'],)).fetchone()
        if proposer:
            notify(
                conn,
                proposer['id'],
                'change_decision',
                'Requirement change ' + status,
                f'The proposed change was {status}.',
                {'project_id': change['project_id'], 'change_id': change_id, 'status': status},
            )
        conn.commit()
    return {'status': status}


class TaskCreate(BaseModel):
    title: str = Field(min_length=2, max_length=300)
    description: str = Field(default='', max_length=5000)
    priority: Literal['low', 'medium', 'high'] = 'medium'
    assignee_id: Optional[int] = None
    due_at: Optional[str] = None
    discussion_id: Optional[str] = None
    requirement_id: Optional[str] = None


@router.post('/projects/{project_id}/tasks')
def create_task(project_id: str, payload: TaskCreate, user=Depends(current_user)):
    user_id = uid(user)
    with open_database(DB_PATH) as conn:
        ensure_schema(conn)
        require_project_role(conn, project_id, user_id, ('owner', 'admin', 'developer'))
        if payload.assignee_id:
            assignee_role = project_role(conn, project_id, int(payload.assignee_id))
            if not assignee_role:
                raise HTTPException(404, 'Assignee is not a project member.')
        ws_link = conn.execute('SELECT workspace_id FROM project_workspaces WHERE project_id=? LIMIT 1', (project_id,)).fetchone()
        created = now_iso()
        task_id = f"task_{secrets.token_urlsafe(10)}"
        conn.execute(
            'INSERT INTO collaboration_tasks (id,project_id,workspace_id,title,description,priority,status,assignee_id,discussion_id,requirement_id,due_at,created_by,created_at,updated_at) '
            'VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (task_id, project_id, ws_link['workspace_id'] if ws_link else None,
             payload.title, payload.description, payload.priority, 'Not Started',
             str(payload.assignee_id) if payload.assignee_id is not None else None,
             payload.discussion_id, payload.requirement_id, payload.due_at, user['name'], created, created),
        )
        if payload.assignee_id:
            notify(
                conn,
                payload.assignee_id,
                'task_assignment',
                'Task assigned',
                f'{user["name"]} assigned you: {payload.title}',
                {'project_id': project_id, 'task_id': task_id},
            )
        conn.commit()
    return {'id': task_id, 'status': 'Not Started'}


@router.get('/projects/{project_id}/tasks')
def list_tasks(project_id: str, page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=100), user=Depends(current_user)):
    user_id = uid(user)
    with open_database(DB_PATH) as conn:
        ensure_schema(conn)
        require_project_role(conn, project_id, user_id, ('owner', 'admin', 'developer', 'viewer'))
        rows = conn.execute(
            'SELECT t.*, u.name AS assignee_name FROM collaboration_tasks t '
            'LEFT JOIN users u ON CAST(u.id AS TEXT) = t.assignee_id '
            'WHERE t.project_id=? ORDER BY t.created_at DESC LIMIT ? OFFSET ?',
            (project_id, limit, (page - 1) * limit),
        ).fetchall()
    return {'tasks': [dict(row) for row in rows]}


class TaskUpdate(BaseModel):
    status: Literal['Not Started', 'In Progress', 'Completed', 'Blocked']


@router.patch('/tasks/{task_id}')
def update_task(task_id: str, payload: TaskUpdate, user=Depends(current_user)):
    user_id = uid(user)
    with open_database(DB_PATH) as conn:
        ensure_schema(conn)
        task = conn.execute('SELECT * FROM collaboration_tasks WHERE id=?', (task_id,)).fetchone()
        if not task:
            raise HTTPException(404, 'Task not found.')
        require_project_role(conn, task['project_id'], user_id, ('owner', 'admin', 'developer'))
        conn.execute('UPDATE collaboration_tasks SET status=?,updated_at=? WHERE id=?', (payload.status, now_iso(), task_id))
        conn.commit()
    return {'ok': True, 'status': payload.status}


@router.get('/projects/{project_id}/changes')
def list_changes(project_id: str, page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=100), user=Depends(current_user)):
    user_id = uid(user)
    with open_database(DB_PATH) as conn:
        ensure_schema(conn)
        require_project_role(conn, project_id, user_id, ('owner', 'admin', 'developer', 'viewer'))
        rows = conn.execute(
            'SELECT * FROM proposed_changes WHERE project_id=? ORDER BY created_at DESC LIMIT ? OFFSET ?',
            (project_id, limit, (page - 1) * limit),
        ).fetchall()
    return {'changes': [dict(row) for row in rows]}


@router.get('/notifications')
def list_notifications(page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=100), user=Depends(current_user)):
    user_id = uid(user)
    with open_database(DB_PATH) as conn:
        ensure_schema(conn)
        rows = conn.execute(
            'SELECT * FROM notifications WHERE user_id=? ORDER BY created_at DESC LIMIT ? OFFSET ?',
            (str(user_id), limit, (page - 1) * limit),
        ).fetchall()
    return {'notifications': [dict(row) for row in rows]}


@router.post('/notifications/{notification_id}/read')
def read_notification(notification_id: str, user=Depends(current_user)):
    user_id = uid(user)
    with open_database(DB_PATH) as conn:
        ensure_schema(conn)
        result = conn.execute('UPDATE notifications SET read=1 WHERE id=? AND user_id=?', (notification_id, str(user_id)))
        conn.commit()
    if result.rowcount == 0:
        raise HTTPException(404, 'Notification not found.')
    return {'ok': True}
