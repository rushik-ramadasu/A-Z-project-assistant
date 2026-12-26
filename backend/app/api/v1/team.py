from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.enums import ActorType
from app.models.project import ProjectMember
from app.models.user import User
from app.services.audit_service import record_audit_event
from app.services.project_service import get_accessible_project, get_owned_project

router = APIRouter(prefix="/projects/{project_id}/members", tags=["team"])


class MemberInviteRequest(BaseModel):
    email: EmailStr
    role: str = "viewer"  # editor | viewer
    can_edit: bool = False
    can_approve: bool = False


class MemberUpdateRequest(BaseModel):
    role: str | None = None
    can_edit: bool | None = None
    can_approve: bool | None = None


@router.get("")
def list_members(
    project_id: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict:
    """List the project owner and all team members with their permissions."""
    project = get_accessible_project(db, project_id, current_user)
    owner = db.get(User, project.owner_id)
    members = db.scalars(
        select(ProjectMember).where(ProjectMember.project_id == project.id)
    ).all()

    result_members = []
    for m in members:
        u = db.get(User, m.user_id)
        if u is None:
            continue
        result_members.append(
            {
                "id": m.id,
                "user_id": u.id,
                "email": u.email,
                "full_name": u.full_name,
                "role": m.role,
                "can_edit": m.can_edit,
                "can_approve": m.can_approve,
                "created_at": m.created_at.isoformat(),
            }
        )

    return {
        "project_id": project.id,
        "owner": {
            "user_id": owner.id if owner else project.owner_id,
            "email": owner.email if owner else "",
            "full_name": owner.full_name if owner else "Owner",
            "role": "owner",
            "can_edit": True,
            "can_approve": True,
        },
        "is_owner": project.owner_id == current_user.id,
        "members": result_members,
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def add_member(
    project_id: str,
    payload: MemberInviteRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict:
    """Owner-only: add a registered user to the project team with explicit permissions."""
    project = get_owned_project(db, project_id, current_user)
    normalized_email = payload.email.strip().lower()
    target_user = db.scalar(select(User).where(func.lower(User.email) == normalized_email))
    if target_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No registered user found with that email. Ask them to create an account first.",
        )
    if target_user.id == project.owner_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="That user is already the project owner.",
        )
    existing = db.scalar(
        select(ProjectMember).where(
            ProjectMember.project_id == project.id,
            ProjectMember.user_id == target_user.id,
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is already a member of this project.",
        )

    role = "editor" if payload.role == "editor" or payload.can_edit else "viewer"
    member = ProjectMember(
        project_id=project.id,
        user_id=target_user.id,
        role=role,
        can_edit=bool(payload.can_edit),
        can_approve=bool(payload.can_approve),
    )
    db.add(member)
    db.flush()

    record_audit_event(
        db,
        project_id=project.id,
        actor_user_id=current_user.id,
        actor_type=ActorType.USER,
        entity_type="project_member",
        entity_id=member.id,
        action="member_added",
        after_state={
            "email": target_user.email,
            "role": member.role,
            "can_edit": member.can_edit,
            "can_approve": member.can_approve,
        },
    )
    db.commit()
    db.refresh(member)
    return {
        "id": member.id,
        "user_id": target_user.id,
        "email": target_user.email,
        "full_name": target_user.full_name,
        "role": member.role,
        "can_edit": member.can_edit,
        "can_approve": member.can_approve,
        "created_at": member.created_at.isoformat(),
    }


@router.patch("/{member_id}")
def update_member_permissions(
    project_id: str,
    member_id: str,
    payload: MemberUpdateRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict:
    """Owner-only: update a team member's role, edit permission, or approval permission."""
    project = get_owned_project(db, project_id, current_user)
    member = db.get(ProjectMember, member_id)
    if member is None or member.project_id != project.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Team member not found",
        )
    before = {
        "role": member.role,
        "can_edit": member.can_edit,
        "can_approve": member.can_approve,
    }
    if payload.role in ("editor", "viewer"):
        member.role = payload.role
        if payload.can_edit is None:
            member.can_edit = payload.role == "editor"
    if payload.can_edit is not None:
        member.can_edit = payload.can_edit
        if payload.role is None:
            member.role = "editor" if payload.can_edit else "viewer"
    if payload.can_approve is not None:
        member.can_approve = payload.can_approve

    record_audit_event(
        db,
        project_id=project.id,
        actor_user_id=current_user.id,
        actor_type=ActorType.USER,
        entity_type="project_member",
        entity_id=member.id,
        action="member_permissions_updated",
        before_state=before,
        after_state={
            "role": member.role,
            "can_edit": member.can_edit,
            "can_approve": member.can_approve,
        },
    )
    db.commit()
    db.refresh(member)
    user = db.get(User, member.user_id)
    return {
        "id": member.id,
        "user_id": member.user_id,
        "email": user.email if user else "",
        "full_name": user.full_name if user else "",
        "role": member.role,
        "can_edit": member.can_edit,
        "can_approve": member.can_approve,
        "created_at": member.created_at.isoformat(),
    }


@router.delete("/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(
    project_id: str,
    member_id: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> None:
    """Owner-only: remove a member from the project team."""
    project = get_owned_project(db, project_id, current_user)
    member = db.get(ProjectMember, member_id)
    if member is None or member.project_id != project.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Team member not found",
        )
    user = db.get(User, member.user_id)
    record_audit_event(
        db,
        project_id=project.id,
        actor_user_id=current_user.id,
        actor_type=ActorType.USER,
        entity_type="project_member",
        entity_id=member.id,
        action="member_removed",
        before_state={"email": user.email if user else "", "role": member.role},
    )
    db.delete(member)
    db.commit()
