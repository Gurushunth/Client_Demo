from fastapi import APIRouter
from sqlalchemy import func, select, true

from ..deps import DB, Admin
from ..models import AuditLog, Organization, Person, User

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("")
def audit_log(db: DB, user: Admin, page: int = 1, action: str | None = None):
    size = 50
    scope = true() if user.role == "super_admin" else AuditLog.organization_id == user.organization_id
    actions = db.scalars(select(AuditLog.action).where(scope).distinct().order_by(AuditLog.action)).all()
    where = [scope] + ([AuditLog.action == action] if action else [])
    rows = db.execute(
        select(AuditLog, User.email, Organization.name, Person.full_name, Person.person_code)
        .outerjoin(User, User.id == AuditLog.user_id)
        .outerjoin(Organization, Organization.id == AuditLog.organization_id)
        .outerjoin(Person, (AuditLog.entity_type == "person") & (Person.id == AuditLog.entity_id))
        .where(*where).order_by(AuditLog.id.desc()).limit(size).offset((max(page, 1) - 1) * size))
    undone = set(
        x for x in db.scalars(
            select(AuditLog.details["source_audit_id"].as_integer())
            .where(scope, AuditLog.action == "undo_merge")
        ) if x is not None
    )
    return {
        "actions": actions, "page_size": size,
        "total": db.scalar(select(func.count()).select_from(AuditLog).where(*where)),
        "undone_merge_ids": sorted(undone),
        "rows": [
            {"id": log.id, "at": log.at, "by": email, "organization": org, "action": log.action,
             "entity_type": log.entity_type, "entity_id": log.entity_id,
             "subject": f"{name} ({code})" if name else None, "details": log.details}
            for log, email, org, name, code in rows],
    }
