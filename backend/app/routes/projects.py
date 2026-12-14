"""Central project knowledge documents, version history, progress, and handover APIs."""

import json
import secrets
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field

from app.database import open_database
from app.routes.auth import current_user
from app.services.access_control import normalize_role, project_role
from app.services.handover_service import (
    build_handover_document,
    build_handover_filename,
    handover_to_markdown,
    parse_handover_markdown,
    render_handover_pdf,
)

DB_PATH = Path(__file__).resolve().parents[2] / 'briefready_auth.sqlite3'
router = APIRouter(prefix='/projects', tags=['Project Documentation'])


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def user_id_for(current: dict) -> int:
    if current.get('id') is not None:
        return int(current['id'])
    raise HTTPException(401, 'This session does not contain a valid user identity.')


@router.get('')
def list_projects(user=Depends(current_user)):
    uid = user_id_for(user)
    with open_database(DB_PATH) as conn:
        rows = conn.execute(
            'SELECT DISTINCT p.* FROM projects p '
            'LEFT JOIN project_members m ON m.project_id = p.id '
            'LEFT JOIN project_workspaces pw ON pw.project_id = p.id '
            'LEFT JOIN workspace_members wm ON wm.workspace_id = pw.workspace_id '
            'WHERE m.user_id = ? OR wm.user_id = ? ORDER BY p.updated_at DESC',
            (uid, str(uid)),
        ).fetchall()
        projects = []
        for row in rows:
            document = json.loads(row['document_json'])
            projects.append({
                'id': row['id'],
                'title': row['title'],
                'document': document,
                'current_version': row['current_version'],
                'current_user_role': project_role(conn, row['id'], uid),
                'created_at': row['created_at'],
                'updated_at': row['updated_at'],
            })
    return {'projects': projects}


class CreateProjectRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    document: Dict = Field(default_factory=dict)


@router.post('')
def create_project(payload: CreateProjectRequest, user=Depends(current_user)):
    uid = user_id_for(user)
    project_id = f"project_{secrets.token_urlsafe(12)}"
    created = now_iso()
    document = payload.document or {}
    document.setdefault('originalClientRequest', '')
    document.setdefault('confirmedRequirements', [])
    document.setdefault('unclearRequirements', [])
    document.setdefault('missingInformation', [])
    document.setdefault('clarificationResponses', [])
    document.setdefault('approvedBrief', {})
    document.setdefault('deliverablesChecklist', [])
    document.setdefault('developmentProgress', [])
    document.setdefault('technicalDecisions', [])
    document.setdefault('pendingTasks', [])
    document.setdefault('importantDiscussions', [])

    with open_database(DB_PATH) as conn:
        conn.execute(
            'INSERT INTO projects (id,owner_id,title,document_json,current_version,created_at,updated_at) VALUES (?,?,?,?,?,?,?)',
            (project_id, uid, payload.title, json.dumps(document), 1, created, created),
        )
        conn.execute(
            'INSERT INTO project_members (project_id,user_id,role,created_at) VALUES (?,?,?,?)',
            (project_id, uid, 'owner', created),
        )
        conn.commit()
    return get_project(project_id, user)


def project_mutation_role(conn, project_id: str, uid: int) -> str:
    return project_role(conn, project_id, uid) or ''


def require_project_access(conn, project_id: str, uid: int):
    row = conn.execute(
        'SELECT p.* FROM projects p '
        'LEFT JOIN project_members m ON m.project_id = p.id '
        'LEFT JOIN project_workspaces pw ON pw.project_id = p.id '
        'LEFT JOIN workspace_members wm ON wm.workspace_id = pw.workspace_id '
        'WHERE p.id = ? AND (m.user_id = ? OR wm.user_id = ?) LIMIT 1',
        (project_id, uid, str(uid)),
    ).fetchone()
    if not row:
        raise HTTPException(404, 'Project not found or you do not have access.')
    return row


@router.get('/{project_id}')
def get_project(project_id: str, user=Depends(current_user)):
    uid = user_id_for(user)
    with open_database(DB_PATH) as conn:
        row = require_project_access(conn, project_id, uid)
        direct_members = conn.execute(
            'SELECT pm.user_id,pm.role,pm.created_at,u.name,u.email FROM project_members pm '
            'JOIN users u ON u.id = pm.user_id WHERE pm.project_id = ?',
            (project_id,),
        ).fetchall()
        ws_members = conn.execute(
            'SELECT u.id AS user_id, wm.role, wm.created_at, u.name, u.email '
            'FROM project_workspaces pw '
            'JOIN workspace_members wm ON wm.workspace_id = pw.workspace_id '
            'JOIN users u ON CAST(u.id AS TEXT) = wm.user_id '
            'WHERE pw.project_id = ?',
            (project_id,),
        ).fetchall()
        linked_workspaces = conn.execute(
            'SELECT w.id, w.name, w.owner_id, wm.role '
            'FROM project_workspaces pw '
            'JOIN workspaces w ON w.id = pw.workspace_id '
            'LEFT JOIN workspace_members wm ON wm.workspace_id = w.id AND wm.user_id = ? '
            'WHERE pw.project_id = ? ORDER BY w.created_at DESC',
            (str(uid), project_id),
        ).fetchall()

        merged_members = {}
        for member in list(direct_members) + list(ws_members):
            key = int(member['user_id'])
            item = dict(member)
            item['role'] = normalize_role(item.get('role')) or item.get('role')
            if key not in merged_members or item['role'] == 'owner':
                merged_members[key] = item

        role = project_role(conn, project_id, uid)

    return {
        'id': row['id'],
        'title': row['title'],
        'document': json.loads(row['document_json']),
        'current_version': row['current_version'],
        'current_user_role': role,
        'created_at': row['created_at'],
        'updated_at': row['updated_at'],
        'members': list(merged_members.values()),
        'workspaces': [dict(ws) for ws in linked_workspaces],
    }


class UpdateProjectRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=200)
    document: Dict
    reason: str = Field(min_length=3, max_length=1000)
    category: Literal['Requirement Amendment', 'Approved Brief', 'Technical Decision', 'Development Progress', 'Discussion', 'General'] = 'General'


@router.put('/{project_id}')
def update_project(project_id: str, payload: UpdateProjectRequest, user=Depends(current_user)):
    uid = user_id_for(user)
    changed_at = now_iso()
    with open_database(DB_PATH) as conn:
        row = require_project_access(conn, project_id, uid)
        role = project_mutation_role(conn, project_id, uid)
        if role not in ('owner', 'admin', 'developer'):
            raise HTTPException(403, 'Viewers cannot modify approved project documentation.')
        if payload.category in ('Requirement Amendment', 'Approved Brief') and role != 'owner':
            raise HTTPException(403, 'Only project owners can approve requirement or approved-brief changes.')

        previous = row['document_json']
        previous_document = json.loads(previous)
        updated_document = payload.document

        if role != 'owner':
            for protected_key in ('originalClientRequest', 'confirmedRequirements', 'approvedBrief'):
                if updated_document.get(protected_key) != previous_document.get(protected_key):
                    raise HTTPException(
                        403,
                        'Only project owners can modify approved requirements, brief sections, or the original client request.',
                    )

        updated_json = json.dumps(updated_document)
        next_title = payload.title or row['title']
        if previous == updated_json and next_title == row['title']:
            return get_project(project_id, user)

        next_version = int(row['current_version']) + 1
        conn.execute(
            'UPDATE projects SET title=?,document_json=?,current_version=?,updated_at=? WHERE id=?',
            (next_title, updated_json, next_version, changed_at, project_id),
        )
        conn.execute(
            'INSERT INTO project_versions (id,project_id,version_number,previous_content,updated_content,changed_by,reason,category,created_at) '
            'VALUES (?,?,?,?,?,?,?,?,?)',
            (f'ver_{secrets.token_urlsafe(12)}', project_id, next_version, previous, updated_json,
             user['name'], payload.reason, payload.category, changed_at),
        )
        conn.commit()
    return get_project(project_id, user)


@router.get('/{project_id}/versions')
def list_versions(project_id: str, page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=100), user=Depends(current_user)):
    uid = user_id_for(user)
    with open_database(DB_PATH) as conn:
        require_project_access(conn, project_id, uid)
        rows = conn.execute(
            'SELECT * FROM project_versions WHERE project_id=? ORDER BY version_number DESC LIMIT ? OFFSET ?',
            (project_id, limit, (page - 1) * limit),
        ).fetchall()
    return {'versions': [dict(row) for row in rows]}


class InviteMemberRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    role: Literal['owner', 'admin', 'developer', 'viewer', 'member', 'reviewer'] = 'developer'


@router.post('/{project_id}/members')
def invite_member(project_id: str, payload: InviteMemberRequest, user=Depends(current_user)):
    uid = user_id_for(user)
    with open_database(DB_PATH) as conn:
        require_project_access(conn, project_id, uid)
        if project_role(conn, project_id, uid) != 'owner':
            raise HTTPException(403, 'Only the project owner can add members.')
        target = conn.execute('SELECT id,name,email FROM users WHERE LOWER(email)=LOWER(?)', (payload.email.strip(),)).fetchone()
        if not target:
            raise HTTPException(404, 'No BriefReady account exists for that email address.')
        existing = conn.execute(
            'SELECT role FROM project_members WHERE project_id=? AND user_id=?',
            (project_id, target['id']),
        ).fetchone()
        if existing:
            raise HTTPException(409, 'This user is already a member of the project.')
        mapped_role = normalize_role(payload.role) or 'developer'
        conn.execute(
            'INSERT INTO project_members (project_id,user_id,role,created_at) VALUES (?,?,?,?)',
            (project_id, target['id'], mapped_role, now_iso()),
        )
        conn.commit()
    return {'ok': True, 'member': dict(target), 'role': mapped_role}


class ProgressUpdate(BaseModel):
    status: Literal['Not Started', 'In Progress', 'Completed', 'Blocked']
    title: str = Field(min_length=2, max_length=300)
    notes: str = Field(default='', max_length=5000)
    category: Literal['Task', 'Technical Decision', 'Implementation Note', 'Maintenance Note', 'Discussion'] = 'Task'


@router.post('/{project_id}/progress')
def add_progress(project_id: str, payload: ProgressUpdate, user=Depends(current_user)):
    uid = user_id_for(user)
    with open_database(DB_PATH) as conn:
        row = require_project_access(conn, project_id, uid)
        role = project_mutation_role(conn, project_id, uid)
        if role not in ('owner', 'admin', 'developer'):
            raise HTTPException(403, 'Viewers cannot add development progress.')
        document = json.loads(row['document_json'])
        entry = {
            'id': f"update_{secrets.token_urlsafe(8)}", 'status': payload.status,
            'title': payload.title, 'notes': payload.notes, 'category': payload.category,
            'author': user['name'], 'timestamp': now_iso(),
        }
        document.setdefault('developmentProgress', []).append(entry)
        conn.execute(
            'INSERT INTO development_progress_entries (id,project_id,author_id,status,category,title,notes,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?)',
            (entry['id'], project_id, str(uid), payload.status, payload.category,
             payload.title, payload.notes, entry['timestamp'], entry['timestamp']),
        )
        if payload.category == 'Technical Decision':
            document.setdefault('technicalDecisions', []).append(entry)
            conn.execute(
                'INSERT INTO technical_decisions (id,project_id,author_id,title,decision,rationale,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?)',
                (entry['id'], project_id, str(uid), payload.title, payload.notes or payload.title, '', entry['timestamp'], entry['timestamp']),
            )
        if payload.status in ('Not Started', 'In Progress', 'Blocked'):
            document.setdefault('pendingTasks', []).append(entry)
        previous = row['document_json']
        updated_json = json.dumps(document)
        next_version = int(row['current_version']) + 1
        changed_at = now_iso()
        conn.execute('UPDATE projects SET document_json=?,current_version=?,updated_at=? WHERE id=?',
                     (updated_json, next_version, changed_at, project_id))
        conn.execute(
            'INSERT INTO project_versions (id,project_id,version_number,previous_content,updated_content,changed_by,reason,category,created_at) VALUES (?,?,?,?,?,?,?,?,?)',
            (f'ver_{secrets.token_urlsafe(12)}', project_id, next_version, previous, updated_json,
             user['name'], f"Recorded {payload.category.lower()}: {payload.title}", 'Development Progress', changed_at),
        )
        conn.commit()
    return get_project(project_id, user)


@router.get('/{project_id}/handover')
def generate_handover(project_id: str, user=Depends(current_user)):
    uid = user_id_for(user)
    with open_database(DB_PATH) as conn:
        row = require_project_access(conn, project_id, uid)
        doc = build_handover_document(conn, row)
    markdown = handover_to_markdown(doc)
    return {
        'markdown': markdown,
        'handover': asdict(doc),
        'filename': build_handover_filename(doc.project_title),
        'generated_at': doc.generated_at,
    }


class HandoverPdfRequest(BaseModel):
    markdown: Optional[str] = Field(default=None, max_length=200000)


@router.get('/{project_id}/handover/pdf')
def download_handover_pdf_get(project_id: str, user=Depends(current_user)):
    return _export_handover_pdf(project_id, user, markdown=None)


@router.post('/{project_id}/handover/pdf')
def download_handover_pdf_post(project_id: str, payload: HandoverPdfRequest, user=Depends(current_user)):
    return _export_handover_pdf(project_id, user, markdown=payload.markdown)


def _export_handover_pdf(project_id: str, user: dict, markdown: Optional[str]):
    uid = user_id_for(user)
    with open_database(DB_PATH) as conn:
        row = require_project_access(conn, project_id, uid)
        if markdown and markdown.strip():
            doc = parse_handover_markdown(markdown, fallback_title=row['title'])
        else:
            doc = build_handover_document(conn, row)
    pdf_bytes = render_handover_pdf(doc)
    filename = build_handover_filename(doc.project_title)
    return Response(
        content=pdf_bytes,
        media_type='application/pdf',
        headers={'Content-Disposition': f'attachment; filename="{filename}"'},
    )
