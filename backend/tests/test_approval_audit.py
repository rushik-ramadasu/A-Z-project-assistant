from fastapi.testclient import TestClient


def _setup_user_and_project(client: TestClient) -> tuple[dict[str, str], str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "lead@example.com",
            "password": "strongpassword123",
            "full_name": "Project Lead",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    proj = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"title": "SDLC Tracker", "domain": "software"},
    )
    assert proj.status_code == 201
    return headers, proj.json()["id"]


def test_proposal_staging_approval_and_audit(client: TestClient) -> None:
    headers, project_id = _setup_user_and_project(client)

    # 1. Stage a requirement proposal (should NOT appear in authoritative context yet)
    prop = client.post(
        f"/api/v1/projects/{project_id}/proposals",
        headers=headers,
        json={
            "proposer_type": "assistant",
            "target_entity_type": "requirement",
            "operation": "create",
            "payload_json": {
                "code": "REQ-001",
                "title": "JWT Authentication",
                "priority": "high",
            },
            "rationale": "Core security requirement",
        },
    )
    assert prop.status_code == 201
    proposal_id = prop.json()["id"]

    ctx_before = client.get(f"/api/v1/projects/{project_id}/context", headers=headers).json()
    assert ctx_before["requirements"] == []

    # 2. Approve proposal -> requirement appears in context + audit event recorded
    approved = client.post(
        f"/api/v1/projects/{project_id}/proposals/{proposal_id}/approve",
        headers=headers,
        json={"review_note": "Looks good"},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    req_id = approved.json()["target_entity_id"]

    ctx_after = client.get(f"/api/v1/projects/{project_id}/context", headers=headers).json()
    assert len(ctx_after["requirements"]) == 1
    assert ctx_after["requirements"][0]["code"] == "REQ-001"

    # 3. Cannot mark requirement validated without a passing TestCase
    bad_val_prop = client.post(
        f"/api/v1/projects/{project_id}/proposals",
        headers=headers,
        json={
            "proposer_type": "assistant",
            "target_entity_type": "requirement",
            "target_entity_id": req_id,
            "operation": "status_change",
            "payload_json": {"validation_status": "validated"},
        },
    ).json()
    fail_approve = client.post(
        f"/api/v1/projects/{project_id}/proposals/{bad_val_prop['id']}/approve",
        headers=headers,
    )
    assert fail_approve.status_code == 422

    # 4. Create a passing TestCase via proposal, then validate requirement succeeds
    tc_prop = client.post(
        f"/api/v1/projects/{project_id}/proposals",
        headers=headers,
        json={
            "proposer_type": "user",
            "target_entity_type": "test_case",
            "operation": "create",
            "payload_json": {
                "requirement_id": req_id,
                "code": "TST-001",
                "title": "Verify JWT login",
                "execution_status": "passing",
            },
        },
    ).json()
    assert (
        client.post(
            f"/api/v1/projects/{project_id}/proposals/{tc_prop['id']}/approve",
            headers=headers,
        ).status_code
        == 200
    )

    ok_approve = client.post(
        f"/api/v1/projects/{project_id}/proposals/{bad_val_prop['id']}/approve",
        headers=headers,
    )
    assert ok_approve.status_code == 200


def test_dependency_cycle_rejected_on_approval(client: TestClient) -> None:
    headers, project_id = _setup_user_and_project(client)

    task_ids: list[str] = []
    for code in ("TSK-001", "TSK-002"):
        p = client.post(
            f"/api/v1/projects/{project_id}/proposals",
            headers=headers,
            json={
                "proposer_type": "user",
                "target_entity_type": "task",
                "operation": "create",
                "payload_json": {"code": code, "title": f"Task {code}"},
            },
        ).json()
        app_resp = client.post(
            f"/api/v1/projects/{project_id}/proposals/{p['id']}/approve",
            headers=headers,
        ).json()
        task_ids.append(app_resp["target_entity_id"])

    # Edge TSK-001 -> TSK-002 succeeds
    e1 = client.post(
        f"/api/v1/projects/{project_id}/proposals",
        headers=headers,
        json={
            "proposer_type": "user",
            "target_entity_type": "dependency",
            "operation": "create",
            "payload_json": {
                "predecessor_task_id": task_ids[0],
                "successor_task_id": task_ids[1],
            },
        },
    ).json()
    assert (
        client.post(
            f"/api/v1/projects/{project_id}/proposals/{e1['id']}/approve",
            headers=headers,
        ).status_code
        == 200
    )

    # Reverse edge TSK-002 -> TSK-001 creates a cycle -> 422
    e2 = client.post(
        f"/api/v1/projects/{project_id}/proposals",
        headers=headers,
        json={
            "proposer_type": "assistant",
            "target_entity_type": "dependency",
            "operation": "create",
            "payload_json": {
                "predecessor_task_id": task_ids[1],
                "successor_task_id": task_ids[0],
            },
        },
    ).json()
    assert (
        client.post(
            f"/api/v1/projects/{project_id}/proposals/{e2['id']}/approve",
            headers=headers,
        ).status_code
        == 422
    )


def test_duplicate_code_or_skill_returns_409_not_500(client: TestClient) -> None:
    headers, project_id = _setup_user_and_project(client)

    for _ in range(2):
        p = client.post(
            f"/api/v1/projects/{project_id}/proposals",
            headers=headers,
            json={
                "proposer_type": "user",
                "target_entity_type": "task",
                "operation": "create",
                "payload_json": {"code": "TSK-DUP", "title": "Task"},
            },
        ).json()
        resp = client.post(
            f"/api/v1/projects/{project_id}/proposals/{p['id']}/approve",
            headers=headers,
        )
    assert resp.status_code == 409

    for _ in range(2):
        s = client.post(
            f"/api/v1/projects/{project_id}/proposals",
            headers=headers,
            json={
                "proposer_type": "user",
                "target_entity_type": "skill",
                "operation": "create",
                "payload_json": {"name": "PostgreSQL", "current_level": 2, "target_level": 4},
            },
        ).json()
        s_resp = client.post(
            f"/api/v1/projects/{project_id}/proposals/{s['id']}/approve",
            headers=headers,
        )
    assert s_resp.status_code == 409
