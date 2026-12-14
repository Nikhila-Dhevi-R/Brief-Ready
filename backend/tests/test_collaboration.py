from fastapi.testclient import TestClient

from app.main import create_app
from app.routes import auth, projects, collaboration


def test_workspace_invitation_discussion_task_and_project_access(tmp_path, monkeypatch):
    db_path = tmp_path / 'auth.sqlite3'
    monkeypatch.setattr(auth, 'DB_PATH', db_path)
    monkeypatch.setattr(projects, 'DB_PATH', db_path)
    monkeypatch.setattr(collaboration, 'DB_PATH', db_path)

    app = create_app()
    owner_client = TestClient(app)
    developer_client = TestClient(app)
    outsider_client = TestClient(app)

    owner_signup = owner_client.post('/api/auth/signup', json={
        'name': 'Owner', 'email': 'owner@example.com',
        'password': 'ownerpassword', 'stage': 'startup'
    })
    assert owner_signup.status_code == 201

    developer_signup = developer_client.post('/api/auth/signup', json={
        'name': 'Developer', 'email': 'developer@example.com',
        'password': 'developerpassword', 'stage': 'student'
    })
    assert developer_signup.status_code == 201

    outsider_signup = outsider_client.post('/api/auth/signup', json={
        'name': 'Outsider', 'email': 'outsider@example.com',
        'password': 'outsiderpassword', 'stage': 'student'
    })
    assert outsider_signup.status_code == 201

    project = owner_client.post('/api/projects', json={
        'title': 'Collaboration Project',
        'document': {'originalClientRequest': 'Build a team dashboard.', 'confirmedRequirements': ['Team dashboard']}
    })
    assert project.status_code == 200
    project_id = project.json()['id']

    workspace = owner_client.post('/api/collaboration/workspaces', json={'name': 'Product Team'})
    assert workspace.status_code == 200
    workspace_id = workspace.json()['id']

    linked = owner_client.post(f'/api/collaboration/workspaces/{workspace_id}/projects', json={'project_id': project_id})
    assert linked.status_code == 200

    invitation = owner_client.post(f'/api/collaboration/workspaces/{workspace_id}/invitations', json={'email': 'developer@example.com', 'role': 'developer'})
    assert invitation.status_code == 200
    code = invitation.json()['code']

    accepted = developer_client.post(f'/api/collaboration/invitations/{code}/accept')
    assert accepted.status_code == 200

    reuse = developer_client.post(f'/api/collaboration/invitations/{code}/accept')
    assert reuse.status_code == 409

    discussion = developer_client.post(f'/api/collaboration/projects/{project_id}/discussions', json={
        'title': 'Dashboard permissions', 'requirement_id': 'req_permissions',
        'body': 'Which roles should manage widgets?'
    })
    assert discussion.status_code == 200

    reply = developer_client.post(f"/api/collaboration/discussions/{discussion.json()['id']}/messages", json={'body': 'I suggest owner, admin, and viewer roles.'})
    assert reply.status_code == 200

    converted = developer_client.post(f"/api/collaboration/discussions/{discussion.json()['id']}/convert", json={
        'kind': 'proposed_requirement', 'requirement_id': 'req_permissions',
        'original_content': 'Team dashboard', 'proposed_content': 'Role-based widget permissions',
        'reason': 'Permissions need to be explicit for implementation.'
    })
    assert converted.status_code == 200

    changes = developer_client.get(f'/api/collaboration/projects/{project_id}/changes?limit=1&page=1')
    assert changes.status_code == 200
    assert [item['id'] for item in changes.json()['changes']] == [converted.json()['id']]
    next_page = developer_client.get(f'/api/collaboration/projects/{project_id}/changes?limit=1&page=2')
    assert next_page.status_code == 200
    assert next_page.json()['changes'] == []
    assert outsider_client.get(f'/api/collaboration/projects/{project_id}/changes').status_code == 403

    rejected = developer_client.post(f"/api/collaboration/changes/{converted.json()['id']}/reject")
    assert rejected.status_code == 403

    approved = owner_client.post(f"/api/collaboration/changes/{converted.json()['id']}/approve")
    assert approved.status_code == 200

    task = developer_client.post(f'/api/collaboration/projects/{project_id}/tasks', json={
        'title': 'Implement role permissions', 'description': 'Apply the approved role model.',
        'priority': 'high', 'assignee_id': owner_signup.json()['id'], 'due_at': '2026-12-20'
    })
    assert task.status_code == 200, task.text

    tasks = developer_client.get(f'/api/collaboration/projects/{project_id}/tasks')
    assert tasks.status_code == 200
    assert len(tasks.json()['tasks']) == 1

    outsider_access = outsider_client.get(f'/api/collaboration/projects/{project_id}/discussions')
    assert outsider_access.status_code == 403
