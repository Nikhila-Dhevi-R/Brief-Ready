from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.database import open_database
from app.main import create_app
from app.routes import auth, collaboration, projects


def _signup(client: TestClient, name: str, email: str, password: str = "password123") -> dict:
    res = client.post(
        "/api/auth/signup",
        json={"name": name, "email": email, "password": password, "stage": "startup"},
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_team_code_collaboration_roles_and_access_control(tmp_path, monkeypatch):
    db_path = tmp_path / "collab_roles.sqlite3"
    monkeypatch.setattr(auth, "DB_PATH", db_path)
    monkeypatch.setattr(projects, "DB_PATH", db_path)
    monkeypatch.setattr(collaboration, "DB_PATH", db_path)

    app = create_app()
    user_a = TestClient(app)
    user_b = TestClient(app)
    user_c = TestClient(app)
    outsider = TestClient(app)

    alice = _signup(user_a, "AliceOwner", "alice.owner@example.com")
    bob = _signup(user_b, "BobMember", "bob.member@example.com")
    carol = _signup(user_c, "CarolJoiner", "carol.joiner@example.com")
    _signup(outsider, "EveOutsider", "eve.outsider@example.com")

    # User A creates a project and a workspace, links the project, and generates a shareable team code.
    created_project = user_a.post(
        "/api/projects",
        json={
            "title": "Shared Team Project",
            "document": {
                "projectOverview": "Central shared project overview.",
                "originalClientRequest": "Build a collaborative portal.",
                "confirmedRequirements": ["Central project view"],
                "approvedBrief": {
                    "project_title": "Shared Team Project",
                    "sections": [{"id": "1", "title": "Project overview", "content": "Shared overview content."}],
                },
                "deliverablesChecklist": [{"id": "c1", "title": "Shared API", "category": "Backend", "completed": False, "status_note": "Confirmed"}],
            },
        },
    )
    assert created_project.status_code == 200
    project_id = created_project.json()["id"]

    ws_res = user_a.post("/api/collaboration/workspaces", json={"name": "Core Engineering"})
    assert ws_res.status_code == 200
    workspace_id = ws_res.json()["id"]

    link_res = user_a.post(f"/api/collaboration/workspaces/{workspace_id}/projects", json={"project_id": project_id})
    assert link_res.status_code == 200

    # Test 1: Generate unpredictable shareable team code (no email restriction) and User B joins same workspace.
    code_res = user_a.post(
        f"/api/collaboration/workspaces/{workspace_id}/invitations",
        json={"role": "viewer"},
    )
    assert code_res.status_code == 200, code_res.text
    team_code = code_res.json()["code"]
    assert code_res.json()["is_team_code"] is True
    assert str(workspace_id) not in team_code

    join_res = user_b.post("/api/collaboration/join", json={"code": team_code})
    assert join_res.status_code == 200, join_res.text
    assert join_res.json()["workspace_id"] == workspace_id
    assert join_res.json()["role"] == "viewer"
    assert [p["id"] for p in join_res.json()["projects"]] == [project_id]

    # Duplicate join is rejected cleanly.
    dup_res = user_b.post("/api/collaboration/join", json={"code": team_code})
    assert dup_res.status_code == 409

    # User B accesses the exact same project (no duplicate workspace or project).
    b_projects = user_b.get("/api/projects").json()["projects"]
    assert [p["id"] for p in b_projects] == [project_id]
    b_project = user_b.get(f"/api/projects/{project_id}").json()
    assert b_project["current_user_role"] == "viewer"
    assert b_project["document"]["approvedBrief"]["sections"][0]["content"] == "Shared overview content."

    # Test 2: User A views members, assigns User B Developer role, and role persists across logout/login.
    members_res = user_a.get(f"/api/collaboration/workspaces/{workspace_id}/members")
    assert members_res.status_code == 200
    assert {m["id"]: m["role"] for m in members_res.json()["members"]} == {
        alice["id"]: "owner",
        bob["id"]: "viewer",
    }

    role_update = user_a.patch(
        f"/api/collaboration/workspaces/{workspace_id}/members/{bob['id']}",
        json={"role": "developer"},
    )
    assert role_update.status_code == 200

    # Owner cannot accidentally remove own ownership without transferring first.
    self_demote = user_a.patch(
        f"/api/collaboration/workspaces/{workspace_id}/members/{alice['id']}",
        json={"role": "developer"},
    )
    assert self_demote.status_code == 400

    # Re-login User B and confirm Developer role persists.
    assert user_b.post("/api/auth/logout").status_code == 200
    assert user_b.post("/api/auth/login", json={"username": "bob.member@example.com", "password": "password123"}).status_code == 200
    b_project_after_login = user_b.get(f"/api/projects/{project_id}").json()
    assert b_project_after_login["current_user_role"] == "developer"

    # Test 3: User B creates a discussion and task, updates task status; User A sees updates immediately.
    disc = user_b.post(
        f"/api/collaboration/projects/{project_id}/discussions",
        json={"title": "API Sync", "body": "Let's align task schema."},
    )
    assert disc.status_code == 200

    task_res = user_b.post(
        f"/api/collaboration/projects/{project_id}/tasks",
        json={"title": "Implement shared refresh", "description": "Sync tasks across clients", "priority": "high", "assignee_id": bob["id"]},
    )
    assert task_res.status_code == 200
    task_id = task_res.json()["id"]

    patch_task = user_b.patch(f"/api/collaboration/tasks/{task_id}", json={"status": "In Progress"})
    assert patch_task.status_code == 200

    a_discussions = user_a.get(f"/api/collaboration/projects/{project_id}/discussions").json()["discussions"]
    assert len(a_discussions) == 1
    assert a_discussions[0]["title"] == "API Sync"

    a_tasks = user_a.get(f"/api/collaboration/projects/{project_id}/tasks").json()["tasks"]
    assert len(a_tasks) == 1
    assert a_tasks[0]["status"] == "In Progress"
    assert a_tasks[0]["assignee_name"] == "BobMember"

    # Test 4: User A changes User B's role to Viewer; User B can read but is blocked on edits.
    demote_res = user_a.patch(
        f"/api/collaboration/workspaces/{workspace_id}/members/{bob['id']}",
        json={"role": "viewer"},
    )
    assert demote_res.status_code == 200

    assert user_b.get(f"/api/projects/{project_id}").status_code == 200
    assert user_b.get(f"/api/collaboration/projects/{project_id}/discussions").status_code == 200
    assert user_b.get(f"/api/collaboration/projects/{project_id}/tasks").status_code == 200
    assert user_b.put(
        f"/api/projects/{project_id}",
        json={"document": b_project_after_login["document"], "reason": "Viewer edit attempt", "category": "General"},
    ).status_code == 403
    assert user_b.post(
        f"/api/projects/{project_id}/progress",
        json={"status": "Completed", "title": "Unauthorized", "notes": "", "category": "Task"},
    ).status_code == 403
    assert user_b.post(
        f"/api/collaboration/projects/{project_id}/discussions",
        json={"title": "Blocked", "body": "Viewer cannot post"},
    ).status_code == 403
    assert user_b.patch(f"/api/collaboration/tasks/{task_id}", json={"status": "Completed"}).status_code == 403
    assert user_b.post(f"/api/collaboration/workspaces/{workspace_id}/invitations", json={"role": "developer"}).status_code == 403

    # Also test Admin role can update project documentation & tasks, while owner-only approvals stay owner-only.
    assert user_a.patch(
        f"/api/collaboration/workspaces/{workspace_id}/members/{bob['id']}",
        json={"role": "admin"},
    ).status_code == 200
    admin_doc = dict(b_project_after_login["document"])
    admin_doc["projectOverview"] = "Updated by Admin"
    assert user_b.put(
        f"/api/projects/{project_id}",
        json={"document": admin_doc, "reason": "Admin documentation update", "category": "General"},
    ).status_code == 200
    assert user_b.put(
        f"/api/projects/{project_id}",
        json={"document": admin_doc, "reason": "Admin brief change", "category": "Approved Brief"},
    ).status_code == 403

    # Test 5: Outsider is denied access to every workspace & project endpoint.
    assert outsider.get(f"/api/projects/{project_id}").status_code == 404
    assert outsider.get(f"/api/projects/{project_id}/handover").status_code == 404
    assert outsider.get(f"/api/collaboration/workspaces/{workspace_id}/members").status_code == 403
    assert outsider.get(f"/api/collaboration/projects/{project_id}/discussions").status_code == 403
    assert outsider.get(f"/api/collaboration/projects/{project_id}/tasks").status_code == 403
    assert outsider.get(f"/api/collaboration/projects/{project_id}/changes").status_code == 403

    # Test 6: Revoke the team code; Carol cannot join using the revoked code.
    inv_id = code_res.json()["invitation_id"]
    revoke_res = user_a.post(f"/api/collaboration/workspaces/{workspace_id}/invitations/{inv_id}/revoke")
    assert revoke_res.status_code == 200

    carol_revoked = user_c.post("/api/collaboration/join", json={"code": team_code})
    assert carol_revoked.status_code == 410

    # Invalid code rejected.
    assert user_c.post("/api/collaboration/join", json={"code": "BR-NONEXISTENT-CODE"}).status_code == 404

    # Expired code rejected.
    expired_res = user_a.post(f"/api/collaboration/workspaces/{workspace_id}/invitations", json={"role": "developer"})
    assert expired_res.status_code == 200
    expired_code = expired_res.json()["code"]
    with open_database(db_path) as conn:
        past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        conn.execute("UPDATE workspace_invitations SET expires_at=? WHERE code=?", (past, expired_code))
        conn.commit()
    assert user_c.post("/api/collaboration/join", json={"code": expired_code}).status_code == 410
