from fastapi import HTTPException, status
from fastapi.testclient import TestClient

from app.core.database import normalize_database_url
from app.services import github_sdlc_service


def _register_and_headers(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "strongpassword123", "full_name": "Regression User"},
    )
    assert resp.status_code == 201, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_normalize_database_url_for_render_postgres() -> None:
    assert (
        normalize_database_url("postgres://user:pass@host:5432/dbname")
        == "postgresql+psycopg://user:pass@host:5432/dbname"
    )
    assert (
        normalize_database_url("postgresql://user:pass@host:5432/dbname")
        == "postgresql+psycopg://user:pass@host:5432/dbname"
    )
    assert (
        normalize_database_url("postgresql+psycopg://user:pass@host:5432/dbname")
        == "postgresql+psycopg://user:pass@host:5432/dbname"
    )
    assert (
        normalize_database_url("sqlite:///./az_assistant.db")
        == "sqlite:///./az_assistant.db"
    )


def test_from_github_cleans_up_project_on_404_sync_failure(client: TestClient, monkeypatch) -> None:
    headers = _register_and_headers(client, "orphan-check@example.com")

    def fake_sync_404(_db, _project, github_token=None, actor_user_id=None):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="GitHub repository not found or is private.",
        )

    monkeypatch.setattr(github_sdlc_service, "sync_repository", fake_sync_404)

    resp = client.post(
        "/api/v1/projects/from-github",
        headers=headers,
        json={"repo_url": "https://github.com/octocat/does-not-exist"},
    )
    assert resp.status_code == 404

    # No orphaned project should remain in the user's project list
    listed = client.get("/api/v1/projects", headers=headers)
    assert listed.status_code == 200
    assert listed.json() == []


def test_from_github_cleans_up_project_on_401_sync_failure(client: TestClient, monkeypatch) -> None:
    headers = _register_and_headers(client, "orphan-401@example.com")

    def fake_sync_401(_db, _project, github_token=None, actor_user_id=None):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid GitHub token.",
        )

    monkeypatch.setattr(github_sdlc_service, "sync_repository", fake_sync_401)

    resp = client.post(
        "/api/v1/projects/from-github",
        headers=headers,
        json={"repo_url": "https://github.com/octocat/private-repo", "github_token": "bad"},
    )
    assert resp.status_code == 401

    listed = client.get("/api/v1/projects", headers=headers)
    assert listed.status_code == 200
    assert listed.json() == []


def test_spa_rejects_path_traversal(client: TestClient) -> None:
    resp = client.get("/../../backend/app/main.py")
    assert resp.status_code in (404, 200)
    assert "def health_check" not in resp.text


def test_parse_github_repo_rejects_spoofed_host() -> None:
    import pytest

    with pytest.raises(HTTPException) as exc:
        github_sdlc_service.parse_github_repo("https://evil.example/github.com/octocat/repo")
    assert exc.value.status_code == 422


def test_gh_get_network_error_returns_502(monkeypatch) -> None:
    import httpx
    import pytest

    def boom(*_args, **_kwargs):
        raise httpx.ConnectError("network down")

    monkeypatch.setattr(httpx, "get", boom)
    with pytest.raises(HTTPException) as exc:
        github_sdlc_service._gh_get("https://api.github.com/repos/a/b", {})
    assert exc.value.status_code == 502


def test_diagram_cache_skips_failures_and_sanitizes_svg(monkeypatch) -> None:
    import httpx
    from app.services import blueprint_service

    blueprint_service._svg_cache.clear()
    calls = {"count": 0}

    class FakeResp:
        def __init__(self, status_code: int, text: str) -> None:
            self.status_code = status_code
            self.text = text

    def fake_post(*_args, **_kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            return FakeResp(503, "temporary outage")
        return FakeResp(
            200,
            '<svg onload="alert(1)"><script>alert(2)</script><rect width="10" height="10"/></svg>',
        )

    def fake_get(*_args, **_kwargs):
        return FakeResp(503, "down")

    monkeypatch.setattr(httpx, "post", fake_post)
    monkeypatch.setattr(httpx, "get", fake_get)

    first = blueprint_service.render_diagram_via_public_api("flowchart LR\n  A-->B")
    assert first["source"] == "fallback_local"
    assert first["svg"] == ""

    # Second call must retry rather than serving cached failure
    second = blueprint_service.render_diagram_via_public_api("flowchart LR\n  A-->B")
    assert second["source"] == "kroki.io"
    assert "<script" not in second["svg"].lower()
    assert "onload=" not in second["svg"].lower()
    assert "<rect" in second["svg"]

    # Third call hits cache (no extra POST)
    third = blueprint_service.render_diagram_via_public_api("flowchart LR\n  A-->B")
    assert third["source"] == "kroki.io"
    assert calls["count"] == 2


def test_blueprint_apply_deduplicates_artifact_and_handles_bad_items(client: TestClient) -> None:
    headers = _register_and_headers(client, "bp-dedup@example.com")
    proj = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"title": "Dedup App", "domain": "software"},
    ).json()
    pid = proj["id"]

    bp = {
        "summary": "Demo blueprint",
        "requirements": ["not-a-dict", {"code": "REQ-001", "title": "Auth flow", "priority": "high"}],
        "decisions": [{"code": "DEC-001", "title": "DB choice", "chosen_option": "PostgreSQL"}],
        "tasks": [{"code": "TSK-001", "title": "Init DB", "estimated_hours": "bad-number"}],
        "skills": [{"name": "FastAPI", "current_level": "bad", "target_level": 99}],
    }
    first = client.post(f"/api/v1/projects/{pid}/blueprint/apply", headers=headers, json={"blueprint": bp})
    assert first.status_code == 200, first.text
    assert first.json()["staged_counts"]["artifacts"] == 1
    assert first.json()["staged_counts"]["requirements"] == 1
    assert first.json()["staged_counts"]["tasks"] == 1
    assert first.json()["staged_counts"]["skills"] == 1

    second = client.post(f"/api/v1/projects/{pid}/blueprint/apply", headers=headers, json={"blueprint": bp})
    assert second.status_code == 200, second.text
    assert second.json()["total_staged"] == 0


def test_research_save_evidence_deduplicates(client: TestClient) -> None:
    headers = _register_and_headers(client, "paper-dedup@example.com")
    pid = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"title": "Research App", "domain": "ai"},
    ).json()["id"]

    payload = {
        "title": "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks",
        "source_url": "https://arxiv.org/abs/2005.11401",
        "citation_text": "Lewis et al. (2020)",
    }
    r1 = client.post(f"/api/v1/projects/{pid}/research/save-evidence", headers=headers, json=payload)
    assert r1.status_code == 201
    assert r1.json()["status"] == "pending"

    r2 = client.post(f"/api/v1/projects/{pid}/research/save-evidence", headers=headers, json=payload)
    assert r2.status_code == 201
    assert r2.json()["proposal_id"] == r1.json()["proposal_id"]


def test_member_role_sync_and_readonly_guidance(client: TestClient) -> None:
    owner_headers = _register_and_headers(client, "owner-sync@example.com")
    viewer_headers = _register_and_headers(client, "viewer-sync@example.com")
    pid = client.post(
        "/api/v1/projects",
        headers=owner_headers,
        json={"title": "Collab App", "domain": "software"},
    ).json()["id"]

    added = client.post(
        f"/api/v1/projects/{pid}/members",
        headers=owner_headers,
        json={"email": "viewer-sync@example.com", "role": "viewer", "can_edit": False, "can_approve": False},
    )
    assert added.status_code == 201
    mid = added.json()["id"]

    # Read-only member can query guidance with propose_changes=False
    ok_guidance = client.post(
        f"/api/v1/projects/{pid}/guidance/query",
        headers=viewer_headers,
        json={"prompt": "Help me plan a new software project.", "module_id": 5, "propose_changes": False},
    )
    assert ok_guidance.status_code == 200

    # Read-only member blocked when requesting proposal creation
    blocked = client.post(
        f"/api/v1/projects/{pid}/guidance/query",
        headers=viewer_headers,
        json={"prompt": "Create a task", "module_id": 5, "propose_changes": True},
    )
    assert blocked.status_code == 403

    # Toggling can_edit=True keeps role synchronized to 'editor'
    patched = client.patch(
        f"/api/v1/projects/{pid}/members/{mid}",
        headers=owner_headers,
        json={"can_edit": True},
    )
    assert patched.status_code == 200
    assert patched.json()["role"] == "editor"
    assert patched.json()["can_edit"] is True


def test_unlink_github_clears_open_drift_alerts(client: TestClient, monkeypatch) -> None:
    headers = _register_and_headers(client, "unlink-drift@example.com")
    pid = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"title": "Drift Clear App", "domain": "software"},
    ).json()["id"]

    # Add an accepted requirement so sync generates an untested_requirement drift alert
    p = client.post(
        f"/api/v1/projects/{pid}/proposals",
        headers=headers,
        json={
            "proposer_type": "user",
            "target_entity_type": "requirement",
            "operation": "create",
            "payload_json": {"code": "REQ-001", "title": "Untested req"},
            "rationale": "test",
        },
    ).json()
    client.post(f"/api/v1/projects/{pid}/proposals/{p['id']}/approve", headers=headers)

    def fake_gh_get(url: str, _headers: dict, params=None):
        if url.endswith("/repos/octocat/hello"):
            return {"default_branch": "main", "html_url": "https://github.com/octocat/hello"}
        if "/actions/runs" in url:
            return {"workflow_runs": []}
        return []

    monkeypatch.setattr(github_sdlc_service, "_gh_get", fake_gh_get)

    linked = client.post(
        f"/api/v1/projects/{pid}/github/link",
        headers=headers,
        json={"repo_url": "https://github.com/octocat/hello"},
    )
    assert linked.status_code == 201
    assert len(linked.json()["drift_alerts"]) >= 1

    unlinked = client.delete(f"/api/v1/projects/{pid}/github/link", headers=headers)
    assert unlinked.status_code == 204

    after = client.get(f"/api/v1/projects/{pid}/github", headers=headers)
    assert after.status_code == 200
    assert after.json()["repository"] is None
    assert after.json()["drift_alerts"] == []


def test_collaborator_sync_logs_collaborator_actor_id(client: TestClient, monkeypatch) -> None:
    owner_headers = _register_and_headers(client, "owner-actor@example.com")
    editor_headers = _register_and_headers(client, "editor-actor@example.com")
    editor_id = client.get("/api/v1/auth/me", headers=editor_headers).json()["id"]
    pid = client.post(
        "/api/v1/projects",
        headers=owner_headers,
        json={"title": "Actor Audit App", "domain": "software"},
    ).json()["id"]

    client.post(
        f"/api/v1/projects/{pid}/members",
        headers=owner_headers,
        json={"email": "editor-actor@example.com", "role": "editor", "can_edit": True, "can_approve": False},
    )

    def fake_gh_get(url: str, _headers: dict, params=None):
        if url.endswith("/repos/octocat/hello"):
            return {"default_branch": "main", "html_url": "https://github.com/octocat/hello"}
        if "/actions/runs" in url:
            return {"workflow_runs": []}
        return []

    monkeypatch.setattr(github_sdlc_service, "_gh_get", fake_gh_get)

    linked = client.post(
        f"/api/v1/projects/{pid}/github/link",
        headers=editor_headers,
        json={"repo_url": "https://github.com/octocat/hello"},
    )
    assert linked.status_code == 201

    audits = client.get(f"/api/v1/projects/{pid}/audit-events", headers=owner_headers).json()
    sync_events = [e for e in audits if e["entity_type"] == "github_sync"]
    assert len(sync_events) == 1
    assert sync_events[0]["actor_user_id"] == editor_id


def test_task_proposal_with_due_date_create_and_update(client: TestClient) -> None:
    headers = _register_and_headers(client, "task-date@example.com")
    pid = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"title": "Date App", "domain": "software"},
    ).json()["id"]

    # Create task proposal with ISO due_date string (previously crashed with 500 TypeError)
    created = client.post(
        f"/api/v1/projects/{pid}/proposals",
        headers=headers,
        json={
            "proposer_type": "user",
            "target_entity_type": "task",
            "operation": "create",
            "payload_json": {
                "code": "TSK-001",
                "title": "Ship release",
                "estimated_hours": 3.0,
                "due_date": "2025-01-01",
            },
            "rationale": "Test due date serialization",
        },
    )
    assert created.status_code == 201, created.text
    prop_id = created.json()["id"]

    approved = client.post(
        f"/api/v1/projects/{pid}/proposals/{prop_id}/approve",
        headers=headers,
        json={"review_note": "ok"},
    )
    assert approved.status_code == 200, approved.text
    task_id = approved.json()["target_entity_id"]

    # Update task due_date
    upd = client.post(
        f"/api/v1/projects/{pid}/proposals",
        headers=headers,
        json={
            "proposer_type": "user",
            "target_entity_type": "task",
            "target_entity_id": task_id,
            "operation": "update",
            "payload_json": {"due_date": "2027-03-15"},
            "rationale": "Extend deadline",
        },
    )
    assert upd.status_code == 201, upd.text
    upd_ok = client.post(
        f"/api/v1/projects/{pid}/proposals/{upd.json()['id']}/approve",
        headers=headers,
    )
    assert upd_ok.status_code == 200, upd_ok.text

    ctx = client.get(f"/api/v1/projects/{pid}/context", headers=headers).json()
    assert ctx["tasks"][0]["due_date"] == "2027-03-15"


def test_sanitize_svg_keeps_foreign_object_labels() -> None:
    from app.services.blueprint_service import _sanitize_svg

    raw = (
        '<svg onload="evil()"><script>alert(1)</script>'
        '<iframe src="https://evil"></iframe>'
        '<foreignObject><div xmlns="http://www.w3.org/1999/xhtml">Patient</div></foreignObject>'
        '</svg>'
    )
    cleaned = _sanitize_svg(raw)
    assert "<script" not in cleaned.lower()
    assert "<iframe" not in cleaned.lower()
    assert "onload=" not in cleaned.lower()
    assert "<foreignObject>" in cleaned
    assert "Patient" in cleaned

