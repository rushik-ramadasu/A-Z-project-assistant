from fastapi import HTTPException, status
from fastapi.testclient import TestClient

from app.core.database import normalize_database_url
from app.services import github_sdlc_service


def _register_and_headers(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "strongpassword123", "full_name": "Regression User"},
    )
    assert resp.status_code == 201, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_normalize_database_url_for_render_postgres() -> None:
    assert (
        normalize_database_url("postgres://user:pass@host:5432/dbname")
        == "postgresql+psycopg://user:pass@host:5432/dbname"
    )
    assert (
        normalize_database_url("postgresql://user:pass@host:5432/dbname")
        == "postgresql+psycopg://user:pass@host:5432/dbname"
    )
    assert (
        normalize_database_url("postgresql+psycopg://user:pass@host:5432/dbname")
        == "postgresql+psycopg://user:pass@host:5432/dbname"
    )
    assert (
        normalize_database_url("sqlite:///./az_assistant.db")
        == "sqlite:///./az_assistant.db"
    )


def test_from_github_cleans_up_project_on_404_sync_failure(client: TestClient, monkeypatch) -> None:
    headers = _register_and_headers(client, "orphan-check@example.com")

    def fake_sync_404(_db, _project, github_token=None):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="GitHub repository not found or is private.",
        )

    monkeypatch.setattr(github_sdlc_service, "sync_repository", fake_sync_404)

    resp = client.post(
        "/api/v1/projects/from-github",
        headers=headers,
        json={"repo_url": "https://github.com/octocat/does-not-exist"},
    )
    assert resp.status_code == 404

    # No orphaned project should remain in the user's project list
    listed = client.get("/api/v1/projects", headers=headers)
    assert listed.status_code == 200
    assert listed.json() == []


def test_from_github_cleans_up_project_on_401_sync_failure(client: TestClient, monkeypatch) -> None:
    headers = _register_and_headers(client, "orphan-401@example.com")

    def fake_sync_401(_db, _project, github_token=None):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid GitHub token.",
        )

    monkeypatch.setattr(github_sdlc_service, "sync_repository", fake_sync_401)

    resp = client.post(
        "/api/v1/projects/from-github",
        headers=headers,
        json={"repo_url": "https://github.com/octocat/private-repo", "github_token": "bad"},
    )
    assert resp.status_code == 401

    listed = client.get("/api/v1/projects", headers=headers)
    assert listed.status_code == 200
    assert listed.json() == []


def test_spa_rejects_path_traversal(client: TestClient) -> None:
    resp = client.get("/../../backend/app/main.py")
    assert resp.status_code in (404, 200)
    assert "def health_check" not in resp.text
