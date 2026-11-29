from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.entities import AuditEvent


def record_audit_event(
    db: Session,
    *,
    actor_user_id: str | None,
    action: str,
    object_type: str,
    object_id: str,
    metadata: dict[str, Any] | None = None,
) -> AuditEvent:
    """Persist an audit event without storing raw file contents or secrets."""
    event = AuditEvent(
        id=str(uuid4()),
        actor_user_id=actor_user_id,
        action=action,
        object_type=object_type,
        object_id=object_id,
        metadata_json=metadata,
    )
    db.add(event)
    db.flush()
    return event
