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


@router.get("/{project_id}/export-readme")
def export_project_readme(
    project_id: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict:
    """Generate a live submission-ready Markdown README.md from accepted project state."""
    from sqlalchemy import select
    from app.models.context import Decision, Evidence, Requirement, Skill, Task, TestCase
    from app.models.enums import ApprovalState, TaskStatus, ValidationStatus
    from app.models.github_sdlc import GitHubRepository
    from app.services import blueprint_service

    project = project_service.get_accessible_project(db, project_id, current_user)
    reqs = sorted(
        db.scalars(select(Requirement).where(Requirement.project_id == project_id, Requirement.approval_state == ApprovalState.ACCEPTED)).all(),
        key=lambda r: r.code,
    )
    decs = sorted(
        db.scalars(select(Decision).where(Decision.project_id == project_id, Decision.approval_state == ApprovalState.ACCEPTED)).all(),
        key=lambda d: d.code,
    )
    tasks = sorted(
        db.scalars(select(Task).where(Task.project_id == project_id, Task.approval_state == ApprovalState.ACCEPTED)).all(),
        key=lambda t: t.code,
    )
    skills = list(
        db.scalars(select(Skill).where(Skill.project_id == project_id, Skill.approval_state == ApprovalState.ACCEPTED)).all()
    )
    tests = sorted(
        db.scalars(select(TestCase).where(TestCase.project_id == project_id, TestCase.approval_state == ApprovalState.ACCEPTED)).all(),
        key=lambda tc: tc.code,
    )
    evidence = list(
        db.scalars(select(Evidence).where(Evidence.project_id == project_id, Evidence.approval_state == ApprovalState.ACCEPTED)).all()
    )
    repo = db.scalar(select(GitHubRepository).where(GitHubRepository.project_id == project_id))
    bp_record = blueprint_service.get_latest_blueprint(db, project_id)
    done_count = sum(1 for t in tasks if t.status == TaskStatus.DONE)
    val_count = sum(1 for r in reqs if r.validation_status == ValidationStatus.VALIDATED)
    pct = round((done_count / len(tasks)) * 100) if tasks else 0

    lines: list[str] = [
        f"# {project.title}",
        "",
        project.description or "Software engineering project managed with A-Z Project Assistant.",
        "",
        f"- **Domain:** {project.domain}",
        f"- **Status:** {project.status.value}",
        f"- **Target Deadline:** {project.target_deadline.isoformat() if project.target_deadline else 'Unset'}",
        f"- **Progress:** {done_count}/{len(tasks)} tasks complete ({pct}%)",
        f"- **Requirements Validated:** {val_count}/{len(reqs)}",
    ]
    if repo:
        lines.append(f"- **Repository:** [{repo.owner}/{repo.repo_name}]({repo.html_url})")

    if reqs:
        lines += ["", "## Requirements", "| Code | Title | Priority | Validation |", "| :--- | :--- | :--- | :--- |"]
        for r in reqs:
            lines.append(f"| {r.code} | {r.title} | {r.priority.value} | {r.validation_status.value} |")

    if decs:
        lines += ["", "## Architecture Decisions"]
        for d in decs:
            lines.append(f"- **{d.code} — {d.title}:** {d.chosen_option or 'Pending'}" + (f" ({d.trade_offs})" if d.trade_offs else ""))

    if tasks:
        lines += ["", "## Implementation Roadmap", "| Code | Task | Phase | Status | Hours |", "| :--- | :--- | :--- | :--- | :--- |"]
        for t in tasks:
            lines.append(f"| {t.code} | {t.title} | {t.phase} | {t.status.value} | {t.actual_hours:g}/{t.estimated_hours:g}h |")

    if tests:
        lines += ["", "## Test Cases", "| Code | Title | Status |", "| :--- | :--- | :--- |"]
        for tc in tests:
            lines.append(f"| {tc.code} | {tc.title} | {tc.execution_status.value} |")

    if skills:
        lines += ["", "## Skills & Learning Roadmap"]
        for s in skills:
            lines.append(f"- **{s.name}:** Level {s.current_level} → {s.target_level}")

    if evidence:
        lines += ["", "## References & Evidence"]
        for ev in evidence:
            lines.append(f"- {ev.citation_text or ev.title}" + (f" — {ev.source_url}" if ev.source_url else ""))

    if bp_record and isinstance(bp_record.blueprint_json, dict):
        diagrams = bp_record.blueprint_json.get("diagrams") or {}
        if diagrams.get("architecture"):
            lines += ["", "## System Architecture", "```mermaid", diagrams["architecture"], "```"]
        if diagrams.get("er_diagram"):
            lines += ["", "## Database ER Diagram", "```mermaid", diagrams["er_diagram"], "```"]

    lines += ["", "---", "*Exported from A-Z Project Assistant.*", ""]
    filename = "".join(ch if ch.isalnum() else "-" for ch in project.title.lower()).strip("-") or "project"
    return {"filename": f"{filename}-README.md", "content": "\n".join(lines)}
