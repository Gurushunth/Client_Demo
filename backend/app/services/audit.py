from typing import Any

from sqlalchemy.orm import Session

from ..models import AuditLog, User


def record(
    db: Session, user: User | None, action: str, entity_type: str, entity_id: int | None = None,
    *, organization_id: int | None = None, **details: Any,
) -> None:
    """Added to the caller's transaction: the change and its log entry commit together."""
    db.add(AuditLog(
        user_id=user.id if user else None,
        organization_id=organization_id or (user.organization_id if user else None),
        action=action, entity_type=entity_type, entity_id=entity_id, details=details,
    ))
