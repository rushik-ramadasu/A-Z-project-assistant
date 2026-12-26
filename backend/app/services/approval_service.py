from collections import defaultdict, deque
from datetime import date, datetime, timezone
from typing import Any

from fastapi import HTTPException, status
from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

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
from app.models.enums import (
    ActorType,
    ApprovalState,
    ProposalOperation,
    ProposalStatus,
    TargetEntityType,
    TestExecutionStatus,
    ValidationStatus,
)
from app.models.governance import Proposal
from app.models.user import User
from app.schemas.context import (
    ArtifactPayload,
    DecisionPayload,
    DecisionUpdatePayload,
    DependencyPayload,
    EvidencePayload,
    RequirementPayload,
    RequirementUpdatePayload,
    SkillPayload,
    SkillUpdatePayload,
    TaskPayload,
    TaskUpdatePayload,
    TestCasePayload,
    TestCaseUpdatePayload,
)
from app.schemas.governance import ProposalCreate
from app.services.audit_service import record_audit_event

_ENTITY_REGISTRY: dict[
    TargetEntityType,
    tuple[type[Any], type[BaseModel], type[BaseModel] | None],
] = {
    TargetEntityType.REQUIREMENT: (Requirement, RequirementPayload, RequirementUpdatePayload),
    TargetEntityType.DECISION: (Decision, DecisionPayload, DecisionUpdatePayload),
    TargetEntityType.TASK: (Task, TaskPayload, TaskUpdatePayload),
    TargetEntityType.DEPENDENCY: (Dependency, DependencyPayload, None),
    TargetEntityType.SKILL: (Skill, SkillPayload, SkillUpdatePayload),
    TargetEntityType.ARTIFACT: (Artifact, ArtifactPayload, ArtifactPayload),
    TargetEntityType.TEST_CASE: (TestCase, TestCasePayload, TestCaseUpdatePayload),
    TargetEntityType.EVIDENCE: (Evidence, EvidencePayload, EvidencePayload),
}


def _serialize_entity(entity: Any) -> dict[str, Any]:
    """Convert an ORM entity to a JSON-serializable dict for audit logging."""
    result: dict[str, Any] = {}
    for col in entity.__table__.columns:
        val = getattr(entity, col.name)
        if isinstance(val, (datetime, date)):
            result[col.name] = val.isoformat()
        elif hasattr(val, "value"):
            result[col.name] = val.value
        else:
            result[col.name] = val
    return result


def _validate_proposal_payload(data: ProposalCreate) -> dict[str, Any]:
    """Validate proposal payload against the target entity's Pydantic schema."""
    _, create_schema, update_schema = _ENTITY_REGISTRY[data.target_entity_type]

    if data.operation == ProposalOperation.CREATE:
        if data.target_entity_id is not None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="target_entity_id must be omitted for create proposals",
            )
        try:
            validated = create_schema.model_validate(data.payload_json)
        except ValidationError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=exc.errors(),
            ) from exc
        return validated.model_dump(mode="json")

    if data.target_entity_id is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="target_entity_id is required for update, status_change, or delete",
        )

    if data.operation in (ProposalOperation.UPDATE, ProposalOperation.STATUS_CHANGE):
        schema = update_schema or create_schema
        try:
            validated = schema.model_validate(data.payload_json)
        except ValidationError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=exc.errors(),
            ) from exc
        return validated.model_dump(mode="json", exclude_unset=True)

    return {}


def _would_create_cycle(
    db: Session,
    project_id: str,
    predecessor_id: str,
    successor_id: str,
) -> bool:
    """Return True if adding predecessor -> successor introduces a cycle in accepted edges."""
    if predecessor_id == successor_id:
        return True

    edges = db.scalars(
        select(Dependency).where(
            Dependency.project_id == project_id,
            Dependency.approval_state == ApprovalState.ACCEPTED,
        )
    ).all()

    adj: dict[str, list[str]] = defaultdict(list)
    for edge in edges:
        adj[edge.predecessor_task_id].append(edge.successor_task_id)

    # Check if predecessor_id is reachable from successor_id
    visited: set[str] = set()
    queue = deque([successor_id])
    while queue:
        curr = queue.popleft()
        if curr == predecessor_id:
            return True
        if curr in visited:
            continue
        visited.add(curr)
        queue.extend(adj.get(curr, []))
    return False


def _enforce_business_rules(
    db: Session,
    project_id: str,
    proposal: Proposal,
    payload: dict[str, Any],
) -> None:
    """Enforce domain integrity rules before committing any approved proposal."""
    if proposal.target_entity_type == TargetEntityType.REQUIREMENT:
        if payload.get("validation_status") == ValidationStatus.VALIDATED:
            if proposal.operation == ProposalOperation.CREATE or not proposal.target_entity_id:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="A requirement cannot be marked validated without passing TestCase evidence.",
                )
            passing_test = db.scalar(
                select(TestCase).where(
                    TestCase.project_id == project_id,
                    TestCase.requirement_id == proposal.target_entity_id,
                    TestCase.approval_state == ApprovalState.ACCEPTED,
                    TestCase.execution_status == TestExecutionStatus.PASSING,
                )
            )
            if passing_test is None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Cannot mark requirement validated: no accepted passing TestCase exists.",
                )

    elif proposal.target_entity_type == TargetEntityType.DEPENDENCY:
        if proposal.operation == ProposalOperation.CREATE:
            pred = db.get(Task, payload["predecessor_task_id"])
            succ = db.get(Task, payload["successor_task_id"])
            if (
                pred is None
                or succ is None
                or pred.project_id != project_id
                or succ.project_id != project_id
            ):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Both tasks in a dependency must belong to the same project.",
                )
            if _would_create_cycle(db, project_id, pred.id, succ.id):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Dependency rejected: adding this edge would create a cycle.",
                )

    elif proposal.target_entity_type == TargetEntityType.TEST_CASE:
        if proposal.operation == ProposalOperation.CREATE:
            req = db.get(Requirement, payload["requirement_id"])
            if req is None or req.project_id != project_id:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="TestCase requirement_id must belong to the same project.",
                )


def create_proposal(
    db: Session,
    project_id: str,
    user: User,
    data: ProposalCreate,
) -> Proposal:
    """Validate and stage a new Proposal without mutating authoritative state."""
    normalized_payload = _validate_proposal_payload(data)
    proposal = Proposal(
        project_id=project_id,
        created_by_user_id=user.id,
        proposer_type=data.proposer_type,
        target_entity_type=data.target_entity_type,
        target_entity_id=data.target_entity_id,
        operation=data.operation,
        payload_json=normalized_payload,
        rationale=data.rationale,
        status=ProposalStatus.PENDING,
    )
    db.add(proposal)
    db.commit()
    db.refresh(proposal)
    return proposal


def list_proposals(
    db: Session,
    project_id: str,
    *,
    status_filter: ProposalStatus | None = None,
) -> list[Proposal]:
    stmt = select(Proposal).where(Proposal.project_id == project_id)
    if status_filter is not None:
        stmt = stmt.where(Proposal.status == status_filter)
    stmt = stmt.order_by(Proposal.created_at.desc())
    return list(db.scalars(stmt).all())


def approve_proposal(
    db: Session,
    project_id: str,
    proposal_id: str,
    reviewer: User,
    review_note: str = "",
) -> Proposal:
    """Validate, atomically apply an approved proposal, and record an AuditEvent."""
    proposal = db.get(Proposal, proposal_id)
    if proposal is None or proposal.project_id != project_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proposal not found",
        )
    if proposal.status != ProposalStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Proposal is already {proposal.status.value}",
        )

    model_cls, create_schema, update_schema = _ENTITY_REGISTRY[proposal.target_entity_type]
    payload = proposal.payload_json or {}

    _enforce_business_rules(db, project_id, proposal, payload)

    orm_payload: dict[str, Any] = payload
    if proposal.operation == ProposalOperation.CREATE:
        orm_payload = create_schema.model_validate(payload).model_dump()
    elif proposal.operation in (ProposalOperation.UPDATE, ProposalOperation.STATUS_CHANGE):
        schema = update_schema or create_schema
        orm_payload = schema.model_validate(payload).model_dump(exclude_unset=True)

    before_state: dict[str, Any] | None = None
    after_state: dict[str, Any] | None = None

    try:
        if proposal.operation == ProposalOperation.CREATE:
            entity = model_cls(
                project_id=project_id,
                approval_state=ApprovalState.ACCEPTED,
                **orm_payload,
            )
            db.add(entity)
            db.flush()
            proposal.target_entity_id = entity.id
            after_state = _serialize_entity(entity)
            action = "created"

        else:
            entity = db.get(model_cls, proposal.target_entity_id)
            if entity is None or entity.project_id != project_id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Target entity not found in this project",
                )
            before_state = _serialize_entity(entity)

            if proposal.operation == ProposalOperation.DELETE:
                entity.approval_state = ApprovalState.SUPERSEDED
                db.flush()
                after_state = _serialize_entity(entity)
                action = "superseded"
            else:
                for key, value in orm_payload.items():
                    setattr(entity, key, value)
                if hasattr(entity, "version"):
                    entity.version = int(entity.version) + 1
                db.flush()
                after_state = _serialize_entity(entity)
                action = (
                    "status_changed"
                    if proposal.operation == ProposalOperation.STATUS_CHANGE
                    else "updated"
                )
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A record with the same code, name, or dependency edge already exists in this project.",
        ) from exc

    proposal.status = ProposalStatus.APPROVED
    proposal.reviewed_by_user_id = reviewer.id
    proposal.reviewed_at = datetime.now(timezone.utc)
    proposal.review_note = review_note

    record_audit_event(
        db,
        project_id=project_id,
        actor_user_id=reviewer.id,
        actor_type=ActorType.USER,
        proposal_id=proposal.id,
        entity_type=proposal.target_entity_type.value,
        entity_id=proposal.target_entity_id or "",
        action=action,
        before_state=before_state,
        after_state=after_state,
    )

    db.commit()
    db.refresh(proposal)
    return proposal


def reject_proposal(
    db: Session,
    project_id: str,
    proposal_id: str,
    reviewer: User,
    review_note: str = "",
) -> Proposal:
    """Reject a pending proposal and record the decision in the audit log."""
    proposal = db.get(Proposal, proposal_id)
    if proposal is None or proposal.project_id != project_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proposal not found",
        )
    if proposal.status != ProposalStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Proposal is already {proposal.status.value}",
        )

    proposal.status = ProposalStatus.REJECTED
    proposal.reviewed_by_user_id = reviewer.id
    proposal.reviewed_at = datetime.now(timezone.utc)
    proposal.review_note = review_note

    record_audit_event(
        db,
        project_id=project_id,
        actor_user_id=reviewer.id,
        actor_type=ActorType.USER,
        proposal_id=proposal.id,
        entity_type=proposal.target_entity_type.value,
        entity_id=proposal.target_entity_id or proposal.id,
        action="proposal_rejected",
        before_state={"status": ProposalStatus.PENDING.value},
        after_state={"status": ProposalStatus.REJECTED.value, "review_note": review_note},
    )

    db.commit()
    db.refresh(proposal)
    return proposal
