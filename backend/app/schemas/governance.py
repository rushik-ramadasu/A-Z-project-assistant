from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import (
    ActorType,
    ProposalOperation,
    ProposalStatus,
    ProposerType,
    TargetEntityType,
)


class ProposalCreate(BaseModel):
    proposer_type: ProposerType = ProposerType.USER
    target_entity_type: TargetEntityType
    target_entity_id: str | None = None
    operation: ProposalOperation
    payload_json: dict[str, Any] = Field(default_factory=dict)
    rationale: str = ""


class ProposalReview(BaseModel):
    review_note: str = ""


class ProposalRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    created_by_user_id: str | None
    proposer_type: ProposerType
    target_entity_type: TargetEntityType
    target_entity_id: str | None
    operation: ProposalOperation
    payload_json: dict[str, Any]
    rationale: str
    status: ProposalStatus
    reviewed_by_user_id: str | None
    reviewed_at: datetime | None
    review_note: str
    created_at: datetime


class AuditEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    actor_user_id: str | None
    actor_type: ActorType
    proposal_id: str | None
    entity_type: str
    entity_id: str
    action: str
    before_state: dict[str, Any] | None
    after_state: dict[str, Any] | None
    created_at: datetime
