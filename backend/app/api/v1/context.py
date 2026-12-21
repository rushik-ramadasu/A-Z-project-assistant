from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.context import (
    Artifact,
    Decision,
    Dependency,
    Evidence,
    Requirement,
    Skill,
    Task,
    TestCase,
)
from app.models.enums import ApprovalState
from app.models.user import User
from app.schemas.context import ProjectContextSnapshot
from app.services.project_service import get_accessible_project

router = APIRouter(prefix="/projects/{project_id}/context", tags=["context"])


@router.get("", response_model=ProjectContextSnapshot)
def get_project_context(
    project_id: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> ProjectContextSnapshot:
    """Return all accepted (authoritative) context records for a project."""
    get_accessible_project(db, project_id, current_user)

    def _accepted(model):
        return list(
            db.scalars(
                select(model).where(
                    model.project_id == project_id,
                    model.approval_state == ApprovalState.ACCEPTED,
                )
            ).all()
        )

    return ProjectContextSnapshot(
        project_id=project_id,
        requirements=_accepted(Requirement),
        decisions=_accepted(Decision),
        tasks=_accepted(Task),
        dependencies=_accepted(Dependency),
        skills=_accepted(Skill),
        artifacts=_accepted(Artifact),
        test_cases=_accepted(TestCase),
        evidence=_accepted(Evidence),
    )
