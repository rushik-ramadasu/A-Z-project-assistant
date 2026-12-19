from fastapi.testclient import TestClient

from app.core.config import settings


class _FakeResponse:
    def __init__(self, status_code: int, payload):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


def test_github_import_context_and_ai_guidance_agent(client: TestClient, monkeypatch) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "agent@example.com",
            "password": "strongpassword123",
            "full_name": "Agent User",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    proj = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"title": "AI Guidance Demo", "domain": "ai"},
    ).json()
    project_id = proj["id"]

    def fake_gh_get(url: str, headers=None, params=None, timeout=15.0):
        if url.endswith("/branches"):
            return _FakeResponse(200, [{"name": "main", "commit": {"sha": "1111aaa"}}])
        if url.endswith("/commits"):
            return _FakeResponse(
                200,
                [
                    {
                        "sha": "1111aaaa2222",
                        "author": {"login": "rushik-ramadasu"},
                        "commit": {
                            "message": "feat(TSK-001): setup backend",
                            "author": {"name": "rushik", "date": "2026-12-19T10:00:00Z"},
                        },
                    }
                ],
            )
        if url.endswith("/pulls"):
            return _FakeResponse(200, [])
        if url.endswith("/issues"):
            return _FakeResponse(
                200,
                [
                    {
                        "number": 5,
                        "title": "Add DAG cycle detection",
                        "state": "open",
                        "labels": [{"name": "enhancement"}],
                        "updated_at": "2026-12-19T10:05:00Z",
                    }
                ],
            )
        if url.endswith("/languages"):
            return _FakeResponse(200, {"Python": 50000, "TypeScript": 30000})
        if url.endswith("/actions/runs"):
            return _FakeResponse(
                200,
                {
                    "workflow_runs": [
                        {
                            "id": 42,
                            "name": "CI",
                            "head_sha": "1111aaaa2222",
                            "head_branch": "main",
                            "status": "completed",
                            "conclusion": "failure",
                            "html_url": "https://github.com/example/repo/actions/runs/42",
                            "updated_at": "2026-12-19T10:08:00Z",
                        }
                    ]
                },
            )
        return _FakeResponse(
            200,
            {"default_branch": "main", "html_url": "https://github.com/example/repo"},
        )

    monkeypatch.setattr("app.services.github_sdlc_service.httpx.get", fake_gh_get)

    # 1. Link & sync GitHub repo
    linked = client.post(
        f"/api/v1/projects/{project_id}/github/link",
        headers=headers,
        json={"repo_url": "https://github.com/example/repo"},
    )
    assert linked.status_code == 201

    # 2. Import repo context -> stages Task + 2 Skills + 1 Artifact proposals
    imported = client.post(
        f"/api/v1/projects/{project_id}/github/import-context",
        headers=headers,
    )
    assert imported.status_code == 200, imported.text
    imp = imported.json()
    assert imp["task_proposals"] == 1
    assert imp["skill_proposals"] == 2
    assert imp["artifact_proposals"] == 1
    assert imp["proposals_created"] == 4

    # Idempotent: calling import-context again creates 0 duplicates
    imported_again = client.post(
        f"/api/v1/projects/{project_id}/github/import-context",
        headers=headers,
    ).json()
    assert imported_again["proposals_created"] == 0

    # Authoritative context is still empty before approval (human-in-the-loop)
    ctx = client.get(f"/api/v1/projects/{project_id}/context", headers=headers).json()
    assert ctx["tasks"] == []
    assert ctx["skills"] == []

    # 3. AI Guidance Agent (deterministic context_engine mode) reads real GitHub signals
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(settings, "openai_api_key", "")
    guidance = client.post(
        f"/api/v1/projects/{project_id}/guidance/query",
        headers=headers,
        json={
            "prompt": "Help me plan a new task for authentication",
            "module_id": 5,
            "propose_changes": True,
        },
    )
    assert guidance.status_code == 200, guidance.text
    g = guidance.json()
    assert g["provider"] == "context_engine"
    assert g["module_id"] == 5
    assert g["signals"]["github_repo"] == "example/repo"
    assert g["signals"]["github_open_issues"] == 1
    assert g["signals"]["github_failing_ci"] == 1
    assert "failing" in g["answer"].lower()
    assert g["staged_proposal"] is not None
    assert g["staged_proposal"]["target_entity_type"] == "task"

    # 4. AI Guidance Agent with Gemini API key mocked
    def fake_gemini_post(url: str, params=None, json=None, timeout=25.0):
        return _FakeResponse(
            200,
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [{"text": "### Gemini Advice\n- Fix failing CI on main first."}]
                        }
                    }
                ]
            },
        )

    monkeypatch.setattr(settings, "gemini_api_key", "fake-key")
    monkeypatch.setattr("app.services.guidance_service.httpx.post", fake_gemini_post)
    g2 = client.post(
        f"/api/v1/projects/{project_id}/guidance/query",
        headers=headers,
        json={"prompt": "What should I fix first?", "module_id": 7, "propose_changes": False},
    )
    assert g2.status_code == 200
    assert g2.json()["provider"] == "gemini"
    assert "Gemini Advice" in g2.json()["answer"]
