from fastapi.testclient import TestClient

from app.core.config import settings


def test_idea_blueprint_generation_and_stage_proposals(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(settings, "openai_api_key", "")

    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "blueprint@example.com",
            "password": "strongpassword123",
            "full_name": "John Wick",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    project_id = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"title": "Smart Health Clinic", "domain": "healthcare"},
    ).json()["id"]

    gen = client.post(
        f"/api/v1/projects/{project_id}/blueprint/generate",
        headers=headers,
        json={
            "idea": "A healthcare appointment and prescription system for clinics with patient and doctor roles",
            "target_users": "Doctors and patients",
            "stage_proposals": False,
        },
    )
    assert gen.status_code == 200, gen.text
    bp = gen.json()["blueprint"]
    assert bp["provider"] == "blueprint_engine"
    assert "Healthcare" in bp["domain_label"]
    assert len(bp["requirements"]) >= 5
    assert len(bp["decisions"]) >= 3
    assert len(bp["tasks"]) >= 6
    assert "flowchart LR" in bp["diagrams"]["architecture"]
    assert "classDiagram" in bp["diagrams"]["class_diagram"]
    assert "Use Cases" in bp["diagrams"]["use_case"]
    assert "erDiagram" in bp["diagrams"]["er_diagram"]
    assert "flowchart TD" in bp["diagrams"]["lifecycle"]
    assert "sequenceDiagram" in bp["diagrams"]["sequence"]

    # Render diagram via public API (mocked Kroki.io response)
    class _FakeSvgResp:
        status_code = 200
        text = "<svg><text>ok</text></svg>"

    monkeypatch.setattr(
        "app.services.blueprint_service.httpx.post",
        lambda *args, **kwargs: _FakeSvgResp(),
    )
    rendered = client.post(
        f"/api/v1/projects/{project_id}/blueprint/render-diagram",
        headers=headers,
        json={"code": bp["diagrams"]["class_diagram"]},
    )
    assert rendered.status_code == 200
    assert rendered.json()["source"] == "kroki.io"
    assert "<svg>" in rendered.json()["svg"]

    # Stage all as proposals (human-in-the-loop)
    applied = client.post(
        f"/api/v1/projects/{project_id}/blueprint/apply",
        headers=headers,
        json={"blueprint": bp},
    )
    assert applied.status_code == 200, applied.text
    assert applied.json()["total_staged"] > 10

    # Calling apply again stages only the artifact (no duplicate req/dec/task/skill codes)
    applied_again = client.post(
        f"/api/v1/projects/{project_id}/blueprint/apply",
        headers=headers,
        json={"blueprint": bp},
    ).json()
    assert applied_again["staged_counts"]["requirements"] == 0
    assert applied_again["staged_counts"]["tasks"] == 0
