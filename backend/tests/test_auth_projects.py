from fastapi.testclient import TestClient


def _register_and_headers(client: TestClient, email: str, full_name: str = "Test User") -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "strongpassword123", "full_name": full_name},
    )
    assert resp.status_code == 201, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_auth_register_login_me(client: TestClient) -> None:
    headers = _register_and_headers(client, "alice@example.com", "Alice")
    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"

    login = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "strongpassword123"},
    )
    assert login.status_code == 200
    assert "access_token" in login.json()


def test_project_crud_and_ownership_isolation(client: TestClient) -> None:
    alice_headers = _register_and_headers(client, "alice@example.com", "Alice")
    bob_headers = _register_and_headers(client, "bob@example.com", "Bob")

    created = client.post(
        "/api/v1/projects",
        headers=alice_headers,
        json={"title": "A-Z Assistant", "description": "Major project", "domain": "ai"},
    )
    assert created.status_code == 201
    project_id = created.json()["id"]

    # Bob cannot read or modify Alice's project
    assert client.get(f"/api/v1/projects/{project_id}", headers=bob_headers).status_code == 403
    assert (
        client.patch(
            f"/api/v1/projects/{project_id}",
            headers=bob_headers,
            json={"title": "Hijacked"},
        ).status_code
        == 403
    )

    # Alice can update and list her project
    updated = client.patch(
        f"/api/v1/projects/{project_id}",
        headers=alice_headers,
        json={"title": "A-Z Assistant v2"},
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "A-Z Assistant v2"

    audit = client.get(f"/api/v1/projects/{project_id}/audit-events", headers=alice_headers)
    assert audit.status_code == 200
    actions = [e["action"] for e in audit.json()]
    assert "created" in actions
    assert "updated" in actions
