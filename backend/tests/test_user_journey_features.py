from fastapi.testclient import TestClient


def _auth(client: TestClient, email: str) -> dict[str, str]:
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "strongpassword123", "full_name": "Student Dev"},
    )
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_real_student_end_to_end_blueprint_guidance_and_export(client: TestClient) -> None:
    headers = _auth(client, "student@campus.edu")
    proj = client.post(
        "/api/v1/projects",
        headers=headers,
        json={
            "title": "Campus Events QR",
            "domain": "events",
            "description": "Campus Event & Attendance Management System with QR check-in and club roles",
            "target_deadline": "2027-03-01",
        },
    )
    assert proj.status_code == 201
    pid = proj.json()["id"]

    # 1. Generate blueprint honoring preferred_stack and Events/QR domain
    gen = client.post(
        f"/api/v1/projects/{pid}/blueprint/generate",
        headers=headers,
        json={
            "idea": "Campus Event & Attendance Management System with QR check-in, club roles, student registration, and real-time analytics",
            "target_users": "College clubs and students",
            "preferred_stack": "Next.js + Supabase",
            "stage_proposals": True,
        },
    )
    assert gen.status_code == 200, gen.text
    bp = gen.json()["blueprint"]
    assert bp["domain_label"] == "Event & Attendance Management System"
    assert "Next.js" in bp["diagrams"]["architecture"]
    assert "Supabase" in bp["diagrams"]["architecture"]
    assert "Event" in bp["diagrams"]["er_diagram"]
    assert "CheckIn" in bp["diagrams"]["class_diagram"]

    # 2. Latest blueprint persisted in DB across sessions
    latest = client.get(f"/api/v1/projects/{pid}/blueprint/latest", headers=headers)
    assert latest.status_code == 200
    assert latest.json()["blueprint"]["domain_label"] == "Event & Attendance Management System"
    assert latest.json()["preferred_stack"] == "Next.js + Supabase"

    # 3. Approve all staged blueprint proposals (requirements, decisions, tasks, skills, artifact)
    props = client.get(f"/api/v1/projects/{pid}/proposals", headers=headers).json()
    assert len(props) >= 15
    for p in props:
        ok = client.post(f"/api/v1/projects/{pid}/proposals/{p['id']}/approve", headers=headers)
        assert ok.status_code == 200, ok.text

    # 4. Stage Blueprint test cases mapped to real REQ-* UUIDs and approve them
    staged_tests = client.post(f"/api/v1/projects/{pid}/blueprint/stage-tests", headers=headers)
    assert staged_tests.status_code == 200, staged_tests.text
    assert staged_tests.json()["staged"] >= 2

    # 5. Stage sequential SDLC task phase dependencies and approve them
    staged_deps = client.post(f"/api/v1/projects/{pid}/blueprint/link-dependencies", headers=headers)
    assert staged_deps.status_code == 200, staged_deps.text
    assert staged_deps.json()["staged"] >= 5

    for p in client.get(f"/api/v1/projects/{pid}/proposals?status=pending", headers=headers).json():
        ok = client.post(f"/api/v1/projects/{pid}/proposals/{p['id']}/approve", headers=headers)
        assert ok.status_code == 200, ok.text

    # 6. DAG planning engine should now recommend TSK-001 (foundation) as first unblocked task
    plan = client.get(f"/api/v1/projects/{pid}/planning/summary", headers=headers).json()
    assert plan["has_cycle"] is False
    assert plan["recommended_tasks"][0]["code"] == "TSK-001"

    # 7. AI Guidance Module 7 returns real folder tree & API routes, and persists messages
    g7 = client.post(
        f"/api/v1/projects/{pid}/guidance/query",
        headers=headers,
        json={"prompt": "How do I build the folder structure and REST API endpoints?", "module_id": 7, "propose_changes": False},
    )
    assert g7.status_code == 200
    assert "backend/" in g7.json()["answer"]
    assert "/api/v1/" in g7.json()["answer"]

    g9 = client.post(
        f"/api/v1/projects/{pid}/guidance/query",
        headers=headers,
        json={"prompt": "Draft a README for my project", "module_id": 9, "propose_changes": False},
    )
    assert g9.status_code == 200
    assert "# Campus Events QR" in g9.json()["answer"]

    msgs = client.get(f"/api/v1/projects/{pid}/guidance/messages", headers=headers).json()
    assert len(msgs["items"]) == 4  # 2 user + 2 assistant turns persisted

    # 8. Export live submission-ready README.md including Mermaid diagrams & live progress
    readme = client.get(f"/api/v1/projects/{pid}/export-readme", headers=headers)
    assert readme.status_code == 200
    md = readme.json()["content"]
    assert "# Campus Events QR" in md
    assert "```mermaid" in md
    assert "REQ-001" in md
    assert "TSK-001" in md
    assert "TST-001" in md
    assert "Next.js" in md

    # 9. Clear chat messages
    cleared = client.delete(f"/api/v1/projects/{pid}/guidance/messages", headers=headers)
    assert cleared.status_code == 200
    assert client.get(f"/api/v1/projects/{pid}/guidance/messages", headers=headers).json()["items"] == []
