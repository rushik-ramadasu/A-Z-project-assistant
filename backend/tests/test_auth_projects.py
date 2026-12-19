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

    # Case-insensitive login should succeed
    login_upper = client.post(
        "/api/v1/auth/login",
        json={"email": "ALICE@EXAMPLE.COM", "password": "strongpassword123"},
    )
    assert login_upper.status_code == 200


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


def test_forgot_password_otp_mfa_reset_flow(client: TestClient, monkeypatch) -> None:
    _register_and_headers(client, "mfa@example.com", "MFA User")

    sent_otps: list[tuple[str, str]] = []

    def fake_send_otp(to_email: str, otp_code: str, full_name: str = "User") -> bool:
        sent_otps.append((to_email, otp_code))
        return True

    monkeypatch.setattr("app.services.email_service.send_otp_email", fake_send_otp)

    # Unknown email still returns generic 200 without sending email
    unknown_resp = client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "nobody@example.com"},
    )
    assert unknown_resp.status_code == 200
    assert sent_otps == []

    # Valid email generates 6-digit OTP
    forgot_resp = client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "mfa@example.com"},
    )
    assert forgot_resp.status_code == 200
    assert forgot_resp.json()["delivery_mode"] == "email"
    assert len(sent_otps) == 1
    otp_code = sent_otps[0][1]
    assert len(otp_code) == 6 and otp_code.isdigit()

    # Wrong OTP fails
    wrong_otp = "000000" if otp_code != "000000" else "999999"
    bad_reset = client.post(
        "/api/v1/auth/reset-password",
        json={
            "email": "mfa@example.com",
            "otp": wrong_otp,
            "new_password": "newstrongpassword123",
        },
    )
    assert bad_reset.status_code == 400

    # Correct OTP resets password
    ok_reset = client.post(
        "/api/v1/auth/reset-password",
        json={
            "email": "mfa@example.com",
            "otp": otp_code,
            "new_password": "newstrongpassword123",
        },
    )
    assert ok_reset.status_code == 200

    # Reusing the same OTP fails
    reuse_reset = client.post(
        "/api/v1/auth/reset-password",
        json={
            "email": "mfa@example.com",
            "otp": otp_code,
            "new_password": "anotherpassword123",
        },
    )
    assert reuse_reset.status_code == 400

    # Old password fails, new password succeeds
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "mfa@example.com", "password": "strongpassword123"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "mfa@example.com", "password": "newstrongpassword123"},
        ).status_code
        == 200
    )
