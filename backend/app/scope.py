"""The one place that decides which rows a user may touch.

Every query on people goes through `visible_persons` or `person_scope`. The
default is "nothing": a role that is not listed here sees no rows.
"""

from fastapi import HTTPException
from sqlalchemy import ColumnElement, Select, and_, false, select, true
from sqlalchemy.orm import Session

from .models import Organization, Person, User


def person_scope(user: User, model=Person) -> ColumnElement[bool]:
    if user.role == "super_admin":
        return true()
    if user.role in ("org_admin", "viewer") and user.organization_id:
        in_org = model.organization_id == user.organization_id
        if user.department_id:
            return and_(in_org, model.department_id == user.department_id)
        return in_org
    if user.role == "dept_staff" and user.organization_id and user.department_id:
        return and_(
            model.organization_id == user.organization_id,
            model.department_id == user.department_id,
        )
    return false()


def visible_persons(user: User) -> Select[tuple[Person]]:
    return select(Person).where(person_scope(user), Person.deleted_at.is_(None))


def get_visible_person(db: Session, user: User, person_id: int, *, lock: bool = False) -> Person:
    query = visible_persons(user).where(Person.id == person_id)
    if lock:
        query = query.with_for_update(of=Person)
    person = db.scalar(query)
    if person is None:
        # 404 and not 403: do not confirm that the record exists elsewhere.
        raise HTTPException(404, "Person not found")
    return person


def organization_scope(user: User) -> ColumnElement[bool]:
    """Organisations and departments the user may see."""
    if user.role == "super_admin":
        return true()
    if user.department_id:
        return Organization.id.in_([user.organization_id, user.department_id])
    if user.organization_id:
        return (Organization.id == user.organization_id) | (
            Organization.parent_id == user.organization_id
        )
    return false()


def is_masked(user: User) -> bool:
    """Viewers see phone and date of birth masked, on screen and in exports."""
    return user.role not in ("super_admin", "org_admin", "dept_staff")
