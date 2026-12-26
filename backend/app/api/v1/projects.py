from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.schemas.project import ProjectCreate, ProjectRead, ProjectUpdate
from app.services import github_sdlc_service, project_service

router = APIRouter(prefix="/projects", tags=["projects"])


class ProjectFromGitHubRequest(BaseModel):
    repo_url: str = Field(min_length=3, max_length=500)
    github_token: str | None = None
    auto_import_proposals: bool = True


@router.post("/from-github", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
def create_project_from_github(
    payload: ProjectFromGitHubRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> ProjectRead:
    """One-click project creation directly from a GitHub repository URL."""
    owner, repo_name = github_sdlc_service.parse_github_repo(payload.repo_url)
    project = project_service.create_project(
        db,
        current_user,
        ProjectCreate(
            title=repo_name,
            domain="software",
            description=f"Imported directly from https://github.com/{owner}/{repo_name}",
        ),
    )
    github_sdlc_service.link_repository(db, project, current_user, payload.repo_url)
    db.refresh(project)
    try:
        github_sdlc_service.sync_repository(
            db, project, github_token=payload.github_token, actor_user_id=current_user.id
        )
    except HTTPException as exc:
        if exc.status_code in (status.HTTP_401_UNAUTHORIZED, status.HTTP_404_NOT_FOUND):
            db.rollback()
            project_service.delete_project(db, project)
        raise
    if payload.auto_import_proposals:
        try:
            github_sdlc_service.import_repo_context_proposals(
                db, project, current_user, github_token=payload.github_token
            )
        except Exception:
            pass
    db.refresh(project)
    return ProjectRead.model_validate(project)


@router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> ProjectRead:
    project = project_service.create_project(db, current_user, payload)
    return ProjectRead.model_validate(project)


@router.get("", response_model=list[ProjectRead])
def list_projects(
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> list[ProjectRead]:
    projects = project_service.list_user_projects(db, current_user)
    return [ProjectRead.model_validate(p) for p in projects]


@router.get("/{project_id}", response_model=ProjectRead)
def get_project(
    project_id: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> ProjectRead:
    project = project_service.get_accessible_project(db, project_id, current_user)
    return ProjectRead.model_validate(project)


@router.patch("/{project_id}", response_model=ProjectRead)
def update_project(
    project_id: str,
    payload: ProjectUpdate,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> ProjectRead:
    project = project_service.get_owned_project(db, project_id, current_user)
    updated = project_service.update_project(db, project, current_user, payload)
    return ProjectRead.model_validate(updated)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project_id: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> None:
    project = project_service.get_owned_project(db, project_id, current_user)
    project_service.delete_project(db, project)
