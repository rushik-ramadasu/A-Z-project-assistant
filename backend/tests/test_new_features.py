from fastapi.testclient import TestClient

from app.core.config import settings


class _FakeResp:
    def __init__(self, status_code: int, payload):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


def test_direct_github_project_ai_tracking_and_research(client: TestClient, monkeypatch) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "full@example.com",
            "password": "strongpassword123",
            "full_name": "John Wick",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    def fake_gh_get(url: str, headers=None, params=None, timeout=15.0):
        if url.endswith("/branches"):
            return _FakeResp(200, [{"name": "main", "commit": {"sha": "aaa111"}}])
        if url.endswith("/commits"):
            return _FakeResp(200, [])
        if url.endswith("/pulls"):
            return _FakeResp(200, [])
        if url.endswith("/issues"):
            return _FakeResp(
                200,
                [
                    {
                        "number": 1,
                        "title": "Build CI pipeline",
                        "state": "open",
                        "labels": [],
                        "updated_at": "2026-12-21T08:00:00Z",
                    }
                ],
            )
        if url.endswith("/languages"):
            return _FakeResp(200, {"Python": 12000})
        if url.endswith("/actions/runs"):
            return _FakeResp(200, {"workflow_runs": []})
        return _FakeResp(
            200,
            {"default_branch": "main", "html_url": "https://github.com/acme/demo-repo"},
        )

    monkeypatch.setattr("app.services.github_sdlc_service.httpx.get", fake_gh_get)

    # 1. Direct GitHub Link -> creates project + links + syncs + stages proposals
    proj_resp = client.post(
        "/api/v1/projects/from-github",
        headers=headers,
        json={"repo_url": "https://github.com/acme/demo-repo"},
    )
    assert proj_resp.status_code == 201, proj_resp.text
    project_id = proj_resp.json()["id"]
    assert proj_resp.json()["title"] == "demo-repo"

    # 2. AI Guidance query gets tracked in ai_guidance_logs AND audit_events
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(settings, "openai_api_key", "")
    q_resp = client.post(
        f"/api/v1/projects/{project_id}/guidance/query",
        headers=headers,
        json={"prompt": "Check my project progress", "module_id": 6},
    )
    assert q_resp.status_code == 200
    hist = client.get(f"/api/v1/projects/{project_id}/guidance/history", headers=headers)
    assert hist.status_code == 200
    assert hist.json()["total"] == 1
    assert hist.json()["items"][0]["provider"] == "context_engine"

    audits = client.get(f"/api/v1/projects/{project_id}/audit-events", headers=headers).json()
    entity_types = {a["entity_type"] for a in audits}
    assert "ai_guidance" in entity_types
    assert "github_sync" in entity_types

    # 3. Research search via OpenAlex (mocked) + save as Evidence Proposal
    def fake_openalex_get(url: str, params=None, headers=None, timeout=15.0):
        return _FakeResp(
            200,
            {
                "results": [
                    {
                        "title": "Retrieval-Augmented Generation for Knowledge-Intensive NLP",
                        "publication_year": 2020,
                        "doi": "https://doi.org/10.48550/arXiv.2005.11401",
                        "cited_by_count": 5000,
                        "authorships": [{"author": {"display_name": "Patrick Lewis"}}],
                        "primary_location": {"source": {"display_name": "NeurIPS"}},
                    }
                ]
            },
        )

    monkeypatch.setattr("app.api.v1.research.httpx.get", fake_openalex_get)
    search_resp = client.get(
        f"/api/v1/projects/{project_id}/research/search",
        params={"q": "RAG"},
        headers=headers,
    )
    assert search_resp.status_code == 200
    paper = search_resp.json()["results"][0]
    assert paper["year"] == 2020

    saved = client.post(
        f"/api/v1/projects/{project_id}/research/save-evidence",
        headers=headers,
        json={
            "title": paper["title"],
            "source_url": paper["source_url"],
            "citation_text": paper["citation_text"],
        },
    )
    assert saved.status_code == 201
    assert saved.json()["status"] == "pending"

    # 4. Learning roadmap generated from accepted Skill gaps
    sp = client.post(
        f"/api/v1/projects/{project_id}/proposals",
        headers=headers,
        json={
            "proposer_type": "user",
            "target_entity_type": "skill",
            "operation": "create",
            "payload_json": {"name": "PostgreSQL", "current_level": 1, "target_level": 4},
        },
    ).json()
    assert (
        client.post(
            f"/api/v1/projects/{project_id}/proposals/{sp['id']}/approve",
            headers=headers,
        ).status_code
        == 200
    )
    roadmap = client.get(
        f"/api/v1/projects/{project_id}/research/learning-roadmap",
        headers=headers,
    )
    assert roadmap.status_code == 200
    assert roadmap.json()["total_gaps"] == 1
    assert roadmap.json()["items"][0]["name"] == "PostgreSQL"
    assert roadmap.json()["items"][0]["estimated_study_hours"] == 12
