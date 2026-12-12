from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.enums import ActorType
from app.models.governance import AuditEvent


def record_audit_event(
    db: Session,
    *,
    project_id: str,
    actor_user_id: str | None,
    actor_type: ActorType,
    entity_type: str,
    entity_id: str,
    action: str,
    proposal_id: str | None = None,
    before_state: dict[str, Any] | None = None,
    after_state: dict[str, Any] | None = None,
) -> AuditEvent:
    """Append an immutable AuditEvent to the current database transaction."""
    event = AuditEvent(
        project_id=project_id,
        actor_user_id=actor_user_id,
        actor_type=actor_type,
        proposal_id=proposal_id,
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        before_state=before_state,
        after_state=after_state,
    )
    db.add(event)
    return event


def list_audit_events(
    db: Session,
    project_id: str,
    *,
    limit: int = 50,
    offset: int = 0,
) -> list[AuditEvent]:
    """Return audit events for a project ordered newest-first."""
    stmt = (
        select(AuditEvent)
        .where(AuditEvent.project_id == project_id)
        .order_by(AuditEvent.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(stmt).all())
