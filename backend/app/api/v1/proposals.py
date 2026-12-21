from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.enums import ProposalStatus
from app.models.user import User
from app.schemas.governance import ProposalCreate, ProposalRead, ProposalReview
from app.services import approval_service
from app.services.project_service import (
    get_accessible_project,
    require_project_approve,
    require_project_edit,
)

router = APIRouter(prefix="/projects/{project_id}/proposals", tags=["proposals"])


@router.post("", response_model=ProposalRead, status_code=status.HTTP_201_CREATED)
def create_proposal(
    project_id: str,
    payload: ProposalCreate,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> ProposalRead:
    require_project_edit(db, project_id, current_user)
    proposal = approval_service.create_proposal(db, project_id, current_user, payload)
    return ProposalRead.model_validate(proposal)


@router.get("", response_model=list[ProposalRead])
def list_proposals(
    project_id: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
    status_filter: Annotated[ProposalStatus | None, Query(alias="status")] = None,
) -> list[ProposalRead]:
    get_accessible_project(db, project_id, current_user)
    proposals = approval_service.list_proposals(db, project_id, status_filter=status_filter)
    return [ProposalRead.model_validate(p) for p in proposals]


@router.post("/{proposal_id}/approve", response_model=ProposalRead)
def approve_proposal(
    project_id: str,
    proposal_id: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
    review: ProposalReview | None = None,
) -> ProposalRead:
    require_project_approve(db, project_id, current_user)
    note = review.review_note if review else ""
    proposal = approval_service.approve_proposal(
        db, project_id, proposal_id, current_user, review_note=note
    )
    return ProposalRead.model_validate(proposal)


@router.post("/{proposal_id}/reject", response_model=ProposalRead)
def reject_proposal(
    project_id: str,
    proposal_id: str,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
    review: ProposalReview | None = None,
) -> ProposalRead:
    require_project_approve(db, project_id, current_user)
    note = review.review_note if review else ""
    proposal = approval_service.reject_proposal(
        db, project_id, proposal_id, current_user, review_note=note
    )
    return ProposalRead.model_validate(proposal)
