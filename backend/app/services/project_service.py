from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.enums import ActorType
from app.models.project import Project, ProjectMember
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


def _get_membership(db: Session, project_id: str, user_id: str) -> ProjectMember | None:
    return db.scalar(
        select(ProjectMember).where(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id == user_id,
        )
    )


def get_owned_project(db: Session, project_id: str, user: User) -> Project:
    """Fetch a project and enforce that the current user is the owner."""
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )
    if project.owner_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the project owner can perform this action",
        )
    return project


def get_accessible_project(db: Session, project_id: str, user: User) -> Project:
    """Fetch a project if the user is the owner OR a team member."""
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )
    if project.owner_id == user.id:
        return project
    member = _get_membership(db, project_id, user.id)
    if member is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this project",
        )
    return project


def require_project_edit(db: Session, project_id: str, user: User) -> Project:
    """Require owner status OR member with can_edit=True."""
    project = get_accessible_project(db, project_id, user)
    if project.owner_id == user.id:
        return project
    member = _get_membership(db, project_id, user.id)
    if member is None or not member.can_edit:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Read-only access: the project owner has not granted edit permission.",
        )
    return project


def require_project_approve(db: Session, project_id: str, user: User) -> Project:
    """Require owner status OR member with can_approve=True."""
    project = get_accessible_project(db, project_id, user)
    if project.owner_id == user.id:
        return project
    member = _get_membership(db, project_id, user.id)
    if member is None or not member.can_approve:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have approval permission on this project.",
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
    """List projects owned by the user or shared with them as a team member."""
    member_project_ids = select(ProjectMember.project_id).where(
        ProjectMember.user_id == user.id
    )
    stmt = (
        select(Project)
        .where(
            or_(
                Project.owner_id == user.id,
                Project.id.in_(member_project_ids),
            )
        )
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
