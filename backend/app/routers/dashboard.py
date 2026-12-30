from collections import Counter
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter
from sqlalchemy import case, func, select

from ..deps import DB, CurrentUser
from ..models import Activity, DuplicatePair, Organization, OrgType, Person, PersonType, SavedFilter
from ..scope import organization_scope, person_scope
from ..services.duplicates import visible_pairs

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("")
def dashboard(db: DB, user: CurrentUser):
    live = (person_scope(user), Person.deleted_at.is_(None))
    organisations = {o.id: o for o in db.scalars(select(Organization).where(organization_scope(user)))}
    org_types = {t.code: t.label for t in db.scalars(select(OrgType).order_by(OrgType.sort_order))}
    person_types = {t.code: t.plural for t in db.scalars(select(PersonType).order_by(PersonType.sort_order))}

    # One pass over the people; the totals below are all sums of these groups.
    groups = db.execute(
        select(Person.organization_id, Person.department_id, Person.person_type, Person.status, func.count())
        .where(*live).group_by(Person.organization_id, Person.department_id, Person.person_type, Person.status))
    by_org_type, by_department, by_type, by_status = Counter(), Counter(), Counter(), Counter()
    names: dict[str, str] = {}
    for org_id, dept_id, person_type, status, n in groups:
        department = organisations[dept_id]
        by_org_type[organisations[org_id].type] += n
        by_department[department.code] += n
        names[department.code] = department.name
        by_type[person_type] += n
        by_status[status] += n

    today = date.today()
    first = date(today.year - 1, today.month, 1)
    month = func.to_char(Activity.event_date, "YYYY-MM")
    everyone = user.role == "super_admin"  # no need to join when nothing is filtered out

    def events(*columns):
        query = select(*columns).select_from(Activity)
        return query if everyone else query.join(Person, Person.id == Activity.person_id).where(*live)

    monthly = dict(db.execute(
        events(month, func.count()).where(Activity.event_date >= first, Activity.event_date <= today)
        .group_by(month)).tuples().all())
    months = [f"{y}-{m:02d}" for y, m in
              ((first.year + (first.month - 1 + i) // 12, (first.month - 1 + i) % 12 + 1) for i in range(13))]
    recent = db.execute(
        select(Activity, Person.id, Person.full_name).join(Person, Person.id == Activity.person_id)
        .where(*live, Activity.event_date <= today)
        .order_by(Activity.event_date.desc(), Activity.id.desc()).limit(6))
    pending = None
    if user.role in ("super_admin", "org_admin"):
        pending = db.scalar(select(func.count()).select_from(
            visible_pairs(user).with_only_columns(DuplicatePair.id).subquery()))

    total_people = sum(by_type.values())
    stale_cutoff = datetime.now(timezone.utc) - timedelta(days=365)
    dq_row = db.execute(
        select(
            func.count().filter(Person.email.is_(None) | (Person.email == "")),
            func.count().filter(Person.phone.is_(None) | (Person.phone == "")),
            func.count().filter(Person.date_of_birth.is_(None)),
            func.count().filter(Person.updated_at < stale_cutoff),
        ).where(*live)
    ).one()
    missing_email, missing_phone, missing_dob, stale_records = dq_row
    if total_people > 0:
        present_fields = (3 * total_people) - (missing_email + missing_phone + missing_dob)
        completeness_pct = round(100 * present_fields / (3 * total_people), 1)
    else:
        completeness_pct = 100.0

    pinned_cohorts = [
        {"id": f.id, "name": f.name, "filters": f.filters}
        for f in db.scalars(
            select(SavedFilter).where(SavedFilter.user_id == user.id, SavedFilter.pinned.is_(True))
            .order_by(SavedFilter.name)
        )
    ]

    return {
        "people": total_people, "active": by_status["active"],
        "organisations": sum(o.kind == "organisation" for o in organisations.values()),
        "departments": sum(o.kind == "department" for o in organisations.values()),
        "activities": db.scalar(events(func.count())), "pending_duplicates": pending,
        "data_quality": {
            "missing_email": missing_email,
            "missing_phone": missing_phone,
            "missing_dob": missing_dob,
            "stale_records": stale_records,
            "completeness_pct": completeness_pct,
        },
        "pinned_cohorts": pinned_cohorts,
        "by_org_type": [{"key": c, "label": label, "count": by_org_type[c]}
                        for c, label in org_types.items() if by_org_type[c]],
        "by_person_type": [{"key": c, "label": label, "count": by_type[c]}
                           for c, label in person_types.items() if by_type[c]],
        "by_department": [{"key": c, "label": names[c], "count": n} for c, n in by_department.most_common(10)],
        "department_total": len(by_department),
        "monthly_activities": [{"month": m, "count": monthly.get(m, 0)} for m in months],
        "recent": [
            {"id": a.id, "person_id": pid, "name": name, "kind": a.kind, "title": a.title,
             "event_date": a.event_date, "result": a.result} for a, pid, name in recent],
    }
