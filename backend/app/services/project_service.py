from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.enums import ActorType
from app.models.project import Project
from app.models.user import User
from app.schemas.project import ProjectCreate, ProjectUpdate
from app.services.audit_service import record_audit_event


def _snapshot_project(project: Project) -> dict:
    return {
        "id": project.id,
        "title": project.title,
        "description": project.description,
        "domain": project.domain,
        "target_deadline": project.target_deadline.isoformat()
        if project.target_deadline
        else None,
        "status": str(project.status),
    }


def get_owned_project(db: Session, project_id: str, user: User) -> Project:
    """Fetch a project and enforce that the current user owns it."""
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )
    if project.owner_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this project",
        )
    return project


def create_project(db: Session, user: User, data: ProjectCreate) -> Project:
    project = Project(
        owner_id=user.id,
        title=data.title,
        description=data.description,
        domain=data.domain,
        target_deadline=data.target_deadline,
    )
    db.add(project)
    db.flush()

    record_audit_event(
        db,
        project_id=project.id,
        actor_user_id=user.id,
        actor_type=ActorType.USER,
        entity_type="project",
        entity_id=project.id,
        action="created",
        before_state=None,
        after_state=_snapshot_project(project),
    )
    db.commit()
    db.refresh(project)
    return project


def list_user_projects(db: Session, user: User) -> list[Project]:
    stmt = (
        select(Project)
        .where(Project.owner_id == user.id)
        .order_by(Project.created_at.desc())
    )
    return list(db.scalars(stmt).all())


def update_project(
    db: Session, project: Project, user: User, data: ProjectUpdate
) -> Project:
    before = _snapshot_project(project)
    updates = data.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(project, field, value)

    db.flush()
    record_audit_event(
        db,
        project_id=project.id,
        actor_user_id=user.id,
        actor_type=ActorType.USER,
        entity_type="project",
        entity_id=project.id,
        action="updated",
        before_state=before,
        after_state=_snapshot_project(project),
    )
    db.commit()
    db.refresh(project)
    return project


def delete_project(db: Session, project: Project) -> None:
    db.delete(project)
    db.commit()
