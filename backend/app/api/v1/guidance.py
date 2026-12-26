from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.schemas.guidance import GuidanceQueryRequest, GuidanceQueryResponse
from app.services import guidance_service
from app.services.project_service import get_accessible_project, require_project_edit

router = APIRouter(prefix="/projects/{project_id}/guidance", tags=["guidance"])


@router.post("/query", response_model=GuidanceQueryResponse)
def query_guidance(
    project_id: str,
    payload: GuidanceQueryRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> GuidanceQueryResponse:
    """Run a context-aware AI guidance query grounded in project + GitHub SDLC state."""
    project = (
        require_project_edit(db, project_id, current_user)
        if payload.propose_changes
        else get_accessible_project(db, project_id, current_user)
    )
    result = guidance_service.run_guidance_query(
        db,
        project,
        current_user,
        prompt=payload.prompt,
        module_id=payload.module_id,
        propose_changes=payload.propose_changes,
    )
    return GuidanceQueryResponse.model_validate(result)


@router.get("/history")
def get_guidance_history(
    project_id: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict:
    """Return tracked AI Guidance Agent query history for this project."""
    project = get_accessible_project(db, project_id, current_user)
    items = guidance_service.list_guidance_history(db, project.id)
    return {"project_id": project.id, "total": len(items), "items": items}


@router.get("/messages")
def get_guidance_messages(
    project_id: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict:
    """Return persisted AI Assistant chat messages for this project."""
    project = get_accessible_project(db, project_id, current_user)
    items = guidance_service.list_guidance_messages(db, project.id)
    return {"project_id": project.id, "items": items}


@router.delete("/messages")
def clear_guidance_messages(
    project_id: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict:
    """Clear the visible chat transcript for this project (keeps immutable audit & AI logs)."""
    require_project_edit(db, project_id, current_user)
    guidance_service.clear_guidance_messages(db, project_id)
    return {"cleared": True}
