from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.services.planning_engine import compute_planning_summary
from app.services.project_service import get_accessible_project

router = APIRouter(prefix="/projects/{project_id}/planning", tags=["planning"])


@router.get("/summary")
def get_planning_summary(
    project_id: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict:
    """Return deterministic DAG, scoring, progress, schedule-risk, and test-coverage metrics."""
    project = get_accessible_project(db, project_id, current_user)
    return compute_planning_summary(db, project)
