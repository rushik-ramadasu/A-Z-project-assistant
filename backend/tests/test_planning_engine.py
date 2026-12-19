from fastapi.testclient import TestClient


def _create_and_approve(client: TestClient, headers: dict, project_id: str, entity_type: str, payload: dict) -> str:
    p = client.post(
        f"/api/v1/projects/{project_id}/proposals",
        headers=headers,
        json={
            "proposer_type": "user",
            "target_entity_type": entity_type,
            "operation": "create",
            "payload_json": payload,
        },
    )
    assert p.status_code == 201, p.text
    app_resp = client.post(
        f"/api/v1/projects/{project_id}/proposals/{p.json()['id']}/approve",
        headers=headers,
    )
    assert app_resp.status_code == 200, app_resp.text
    return app_resp.json()["target_entity_id"]


def test_deterministic_planning_summary(client: TestClient) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "plan@example.com",
            "password": "strongpassword123",
            "full_name": "Planner User",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    project_id = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"title": "Planning Demo", "domain": "software"},
    ).json()["id"]

    req_id = _create_and_approve(
        client,
        headers,
        project_id,
        "requirement",
        {"code": "REQ-001", "title": "Core API", "priority": "high"},
    )
    _create_and_approve(
        client,
        headers,
        project_id,
        "test_case",
        {
            "requirement_id": req_id,
            "code": "TST-001",
            "title": "API responds",
            "execution_status": "passing",
        },
    )
    t1 = _create_and_approve(
        client,
        headers,
        project_id,
        "task",
        {"code": "TSK-001", "title": "Schema", "estimated_hours": 4.0, "status": "done"},
    )
    t2 = _create_and_approve(
        client,
        headers,
        project_id,
        "task",
        {"code": "TSK-002", "title": "Service", "estimated_hours": 4.0, "status": "todo"},
    )
    t3 = _create_and_approve(
        client,
        headers,
        project_id,
        "task",
        {"code": "TSK-003", "title": "UI", "estimated_hours": 2.0, "status": "todo"},
    )
    _create_and_approve(
        client,
        headers,
        project_id,
        "dependency",
        {"predecessor_task_id": t1, "successor_task_id": t2},
    )
    _create_and_approve(
        client,
        headers,
        project_id,
        "dependency",
        {"predecessor_task_id": t2, "successor_task_id": t3},
    )
    _create_and_approve(
        client,
        headers,
        project_id,
        "skill",
        {"name": "FastAPI", "current_level": 2, "target_level": 5, "learning_priority": 1.5},
    )

    summary = client.get(f"/api/v1/projects/{project_id}/planning/summary", headers=headers)
    assert summary.status_code == 200, summary.text
    s = summary.json()
    assert s["has_cycle"] is False
    assert s["topological_order_codes"] == ["TSK-001", "TSK-002", "TSK-003"]
    assert s["weighted_progress_pct"] == 40.0
    assert s["req_test_coverage_pct"] == 100.0
    # TSK-002 is feasible (TSK-001 done), TSK-003 is waiting on TSK-002
    assert [t["code"] for t in s["recommended_tasks"]] == ["TSK-002"]
    assert s["skill_gaps"][0]["name"] == "FastAPI"
    assert s["skill_gaps"][0]["priority_score"] == 4.5
