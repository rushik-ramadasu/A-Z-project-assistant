from fastapi.testclient import TestClient


class _FakeResponse:
    def __init__(self, status_code: int, payload):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


def test_link_sync_and_unlink_github_repo(client: TestClient, monkeypatch) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "gh@example.com",
            "password": "strongpassword123",
            "full_name": "GH User",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    proj = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"title": "Repo Linked Project", "domain": "software"},
    ).json()
    project_id = proj["id"]

    def fake_httpx_get(url: str, headers=None, params=None, timeout=15.0):
        if url.endswith("/branches"):
            return _FakeResponse(
                200,
                [{"name": "feat/TSK-001-auth", "commit": {"sha": "abc1234"}}],
            )
        if url.endswith("/commits"):
            return _FakeResponse(
                200,
                [
                    {
                        "sha": "abc123456789",
                        "author": {"login": "rushik-ramadasu"},
                        "commit": {
                            "message": "feat(TSK-001): implement auth [REQ-001]",
                            "author": {"name": "rushik", "date": "2026-12-12T10:00:00Z"},
                        },
                    }
                ],
            )
        if url.endswith("/pulls"):
            return _FakeResponse(
                200,
                [
                    {
                        "number": 1,
                        "title": "Add TSK-001 auth",
                        "state": "open",
                        "head": {"ref": "feat/TSK-001-auth"},
                        "base": {"ref": "main"},
                        "merged_at": None,
                        "updated_at": "2026-12-12T10:05:00Z",
                    }
                ],
            )
        if url.endswith("/issues"):
            return _FakeResponse(
                200,
                [
                    {
                        "number": 2,
                        "title": "Document setup",
                        "state": "open",
                        "labels": [{"name": "docs"}],
                        "updated_at": "2026-12-12T10:06:00Z",
                    }
                ],
            )
        if url.endswith("/actions/runs"):
            return _FakeResponse(
                200,
                {
                    "workflow_runs": [
                        {
                            "id": 999,
                            "name": "CI",
                            "head_sha": "abc123456789",
                            "head_branch": "main",
                            "status": "completed",
                            "conclusion": "success",
                            "html_url": "https://github.com/rushik-ramadasu/A-Z-project-assistant/actions/runs/999",
                            "updated_at": "2026-12-12T10:10:00Z",
                        }
                    ]
                },
            )
        return _FakeResponse(
            200,
            {
                "default_branch": "main",
                "html_url": "https://github.com/rushik-ramadasu/A-Z-project-assistant",
            },
        )

    monkeypatch.setattr("app.services.github_sdlc_service.httpx.get", fake_httpx_get)

    linked = client.post(
        f"/api/v1/projects/{project_id}/github/link",
        headers=headers,
        json={"repo_url": "https://github.com/rushik-ramadasu/A-Z-project-assistant"},
    )
    assert linked.status_code == 201, linked.text
    body = linked.json()
    assert body["repository"]["owner"] == "rushik-ramadasu"
    assert body["repository"]["repo_name"] == "A-Z-project-assistant"
    assert body["commits"][0]["linked_task_codes"] == ["TSK-001"]
    assert body["commits"][0]["linked_req_codes"] == ["REQ-001"]
    assert body["branches"][0]["linked_task_code"] == "TSK-001"
    assert len(body["pull_requests"]) == 1
    assert len(body["issues"]) == 1
    assert body["ci_runs"][0]["conclusion"] == "success"

    # Unlink works cleanly
    unlinked = client.delete(f"/api/v1/projects/{project_id}/github/link", headers=headers)
    assert unlinked.status_code == 204
    after = client.get(f"/api/v1/projects/{project_id}/github", headers=headers).json()
    assert after["repository"] is None


def test_github_rate_limit_falls_back_to_atom_commits(client: TestClient, monkeypatch) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "rl@example.com",
            "password": "strongpassword123",
            "full_name": "Rate Limit User",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    project_id = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"title": "Atom Fallback Project", "domain": "software"},
    ).json()["id"]

    atom_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <entry>
        <id>tag:github.com,2008:Grit::Commit/deadbeef12345678</id>
        <updated>2026-12-19T12:00:00Z</updated>
        <title>feat(TSK-002): add intent model [REQ-003]</title>
        <author><name>rushik-ramadasu</name></author>
      </entry>
    </feed>"""

    class _TextResponse:
        status_code = 200
        text = atom_xml

    def fake_get(url: str, headers=None, params=None, timeout=15.0):
        if url.endswith("/commits.atom"):
            return _TextResponse()
        return _FakeResponse(403, {"message": "API rate limit exceeded"})

    monkeypatch.setattr("app.services.github_sdlc_service.httpx.get", fake_get)

    linked = client.post(
        f"/api/v1/projects/{project_id}/github/link",
        headers=headers,
        json={"repo_url": "https://github.com/rushik-ramadasu/customer_subscription_intent"},
    )
    assert linked.status_code == 201, linked.text
    body = linked.json()
    assert body["repository"]["sync_status"] == "rate_limited"
    assert len(body["commits"]) == 1
    assert body["commits"][0]["linked_task_codes"] == ["TSK-002"]
    assert body["commits"][0]["linked_req_codes"] == ["REQ-003"]
