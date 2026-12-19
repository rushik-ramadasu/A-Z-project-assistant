from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.schemas.github_sdlc import (
    GitHubImportContextResponse,
    GitHubLinkRequest,
    GitHubSDLCStatusResponse,
    GitHubSyncRequest,
)
from app.services import github_sdlc_service
from app.services.project_service import get_owned_project

router = APIRouter(prefix="/projects/{project_id}/github", tags=["github-sdlc"])


@router.get("", response_model=GitHubSDLCStatusResponse)
def get_github_sdlc(
    project_id: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> GitHubSDLCStatusResponse:
    project = get_owned_project(db, project_id, current_user)
    data = github_sdlc_service.get_sdlc_status(db, project)
    return GitHubSDLCStatusResponse.model_validate(data)


@router.post("/link", response_model=GitHubSDLCStatusResponse, status_code=status.HTTP_201_CREATED)
def link_github_repo(
    project_id: str,
    payload: GitHubLinkRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> GitHubSDLCStatusResponse:
    project = get_owned_project(db, project_id, current_user)
    github_sdlc_service.link_repository(db, project, current_user, payload.repo_url)
    db.refresh(project)
    github_sdlc_service.sync_repository(db, project, github_token=payload.github_token)
    data = github_sdlc_service.get_sdlc_status(db, project)
    return GitHubSDLCStatusResponse.model_validate(data)


@router.post("/sync", response_model=GitHubSDLCStatusResponse)
def sync_github_repo(
    project_id: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
    payload: GitHubSyncRequest | None = None,
) -> GitHubSDLCStatusResponse:
    project = get_owned_project(db, project_id, current_user)
    token = payload.github_token if payload else None
    github_sdlc_service.sync_repository(db, project, github_token=token)
    data = github_sdlc_service.get_sdlc_status(db, project)
    return GitHubSDLCStatusResponse.model_validate(data)


@router.post("/import-context", response_model=GitHubImportContextResponse)
def import_github_context(
    project_id: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
    payload: GitHubSyncRequest | None = None,
) -> GitHubImportContextResponse:
    """Draft Proposals (Tasks, Skills, Artifact) from the linked GitHub repo."""
    project = get_owned_project(db, project_id, current_user)
    token = payload.github_token if payload else None
    result = github_sdlc_service.import_repo_context_proposals(
        db, project, current_user, github_token=token
    )
    return GitHubImportContextResponse.model_validate(result)


@router.delete("/link", status_code=status.HTTP_204_NO_CONTENT)
def unlink_github_repo(
    project_id: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> None:
    project = get_owned_project(db, project_id, current_user)
    github_sdlc_service.unlink_repository(db, project, current_user)
