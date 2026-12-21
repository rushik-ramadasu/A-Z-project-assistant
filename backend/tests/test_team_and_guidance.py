from fastapi.testclient import TestClient


def _register(client: TestClient, email: str, name: str) -> dict[str, str]:
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "strongpassword123", "full_name": name},
    )
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_team_permissions_rbac_and_ai_guidance_quality(client: TestClient, monkeypatch) -> None:
    owner_h = _register(client, "owner@example.com", "Owner User")
    teammate_h = _register(client, "mate@example.com", "Teammate User")

    proj = client.post(
        "/api/v1/projects",
        headers=owner_h,
        json={"title": "Team RBAC App", "domain": "software"},
    ).json()
    pid = proj["id"]

    # Teammate initially cannot access
    assert client.get(f"/api/v1/projects/{pid}", headers=teammate_h).status_code == 403

    # Owner adds teammate as read-only viewer
    added = client.post(
        f"/api/v1/projects/{pid}/members",
        headers=owner_h,
        json={
            "email": "mate@example.com",
            "role": "viewer",
            "can_edit": False,
            "can_approve": False,
        },
    )
    assert added.status_code == 201, added.text
    member_id = added.json()["id"]

    # Teammate can READ project & context, but CANNOT create proposals or approve
    assert client.get(f"/api/v1/projects/{pid}", headers=teammate_h).status_code == 200
    assert (
        client.post(
            f"/api/v1/projects/{pid}/proposals",
            headers=teammate_h,
            json={
                "proposer_type": "user",
                "target_entity_type": "task",
                "operation": "create",
                "payload_json": {"code": "TSK-001", "title": "Unauthorized"},
            },
        ).status_code
        == 403
    )

    # Owner grants edit permission -> teammate can create proposal, still cannot approve
    upd = client.patch(
        f"/api/v1/projects/{pid}/members/{member_id}",
        headers=owner_h,
        json={"role": "editor", "can_edit": True, "can_approve": False},
    )
    assert upd.status_code == 200
    prop = client.post(
        f"/api/v1/projects/{pid}/proposals",
        headers=teammate_h,
        json={
            "proposer_type": "user",
            "target_entity_type": "task",
            "operation": "create",
            "payload_json": {"code": "TSK-001", "title": "Authorized Task"},
        },
    )
    assert prop.status_code == 201
    prop_id = prop.json()["id"]
    assert (
        client.post(
            f"/api/v1/projects/{pid}/proposals/{prop_id}/approve",
            headers=teammate_h,
        ).status_code
        == 403
    )

    # Owner grants approval permission -> teammate can approve
    assert (
        client.patch(
            f"/api/v1/projects/{pid}/members/{member_id}",
            headers=owner_h,
            json={"can_approve": True},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/projects/{pid}/proposals/{prop_id}/approve",
            headers=teammate_h,
        ).status_code
        == 200
    )

    # Improved AI Guidance response gives actionable suggestions (no "Request noted:" echo)
    guidance = client.post(
        f"/api/v1/projects/{pid}/guidance/query",
        headers=owner_h,
        json={"prompt": "what new thing can i do to make this project better", "module_id": 10},
    )
    assert guidance.status_code == 200
    answer = guidance.json()["answer"]
    assert "Request noted:" not in answer
    assert "Concrete Ways to Improve" in answer
    assert "Requirements" in answer

    # Remove teammate -> access revoked
    assert (
        client.delete(
            f"/api/v1/projects/{pid}/members/{member_id}",
            headers=owner_h,
        ).status_code
        == 204
    )
    assert client.get(f"/api/v1/projects/{pid}", headers=teammate_h).status_code == 403
