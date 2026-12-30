from fastapi import APIRouter
from sqlalchemy import func, select

from ..deps import DB, CurrentUser
from ..models import Organization, OrgType, Person, PersonType
from ..reference import ACTIVITY_KINDS, GENDERS, STATUSES
from ..scope import organization_scope, person_scope

router = APIRouter(prefix="/meta", tags=["meta"])


@router.get("")
def meta(db: DB, user: CurrentUser):
    """Everything the filter panel and forms need, limited to the user's scope."""
    orgs = db.scalars(
        select(Organization).where(organization_scope(user)).order_by(Organization.name)).all()
    live = (person_scope(user), Person.deleted_at.is_(None))
    class_year = Person.attributes["class_year"].astext
    years = [y for y in db.scalars(select(class_year).where(*live).distinct()) if y]
    return {
        "org_types": [
            {"code": t.code, "label": t.label, "person_types": t.person_types}
            for t in db.scalars(select(OrgType).order_by(OrgType.sort_order))],
        "person_types": [
            {"code": t.code, "label": t.label, "plural": t.plural, "fields": t.fields}
            for t in db.scalars(select(PersonType).order_by(PersonType.sort_order))],
        "organizations": [
            {"id": o.id, "code": o.code, "name": o.name, "type": o.type}
            for o in orgs if o.kind == "organisation"],
        "departments": [
            {"id": o.id, "code": o.code, "name": o.name, "organization_id": o.parent_id}
            for o in orgs if o.kind == "department"],
        "cities": db.scalars(
            select(Person.city).where(*live).group_by(Person.city).order_by(func.count().desc())
            .limit(300)).all(),
        "class_years": sorted(years, key=lambda y: (
            y.startswith("Class"), int("".join(c for c in y if c.isdigit()) or 0), y)),
        "statuses": STATUSES, "genders": GENDERS, "activity_kinds": ACTIVITY_KINDS,
    }
