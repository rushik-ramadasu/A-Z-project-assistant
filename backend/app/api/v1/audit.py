from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.schemas.governance import AuditEventRead
from app.services import audit_service
from app.services.project_service import get_accessible_project

router = APIRouter(prefix="/projects/{project_id}/audit-events", tags=["audit"])


@router.get("", response_model=list[AuditEventRead])
def list_audit_events(
    project_id: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[AuditEventRead]:
    get_accessible_project(db, project_id, current_user)
    events = audit_service.list_audit_events(db, project_id, limit=limit, offset=offset)
    return [AuditEventRead.model_validate(e) for e in events]
