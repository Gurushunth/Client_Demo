import time

from fastapi import APIRouter, HTTPException
from sqlalchemy import func, select, text, update as sql_update
from sqlalchemy.dialects.postgresql import insert

from ..deps import DB, CurrentUser, Editor
from ..models import Activity, AuditLog, Organization, Person, User
from ..schemas import ActivityIn, BulkActivityIn, BulkStatusIn, PersonCreate, PersonIn, PersonUpdate, SearchIn
from ..scope import get_visible_person
from ..services import audit, duplicates
from ..services.people import (
    build_query, clean_attributes, order, person_out, selected_persons, validate_placement, with_organisations,
)

router = APIRouter(prefix="/persons", tags=["people"])

EDITABLE = [name for name in PersonIn.model_fields]


@router.post("/search")
def search(data: SearchIn, db: DB, user: CurrentUser):
    started = time.perf_counter()
    query = build_query(db, user, data.filter)
    total = db.scalar(select(func.count()).select_from(query.statement.subquery()))
    page = with_organisations(order(query, data.sort, data.descending))
    page = page.limit(data.page_size).offset((data.page - 1) * data.page_size)
    rows = [person_out(p, user) for p in db.scalars(page)]
    return {
        "rows": rows, "total": total, "page": data.page, "page_size": data.page_size,
        "fuzzy_words": query.fuzzy_words, "took_ms": round((time.perf_counter() - started) * 1000),
    }


@router.get("/{person_id}")
def detail(person_id: int, db: DB, user: CurrentUser):
    merged_into = db.scalar(select(Person.merged_into_id).where(Person.id == person_id))
    if merged_into:
        # Old links keep working, if the user may see the record that was kept.
        kept = get_visible_person(db, user, merged_into)
        raise HTTPException(404, {
            "code": "merged", "into": kept.id, "message": f"This record was merged into {kept.person_code}."})
    person = get_visible_person(db, user, person_id)
    events = db.scalars(
        select(Activity).where(Activity.person_id == person_id)
        .order_by(Activity.event_date.desc(), Activity.id.desc()))
    history = []
    if user.role != "viewer":  # changes contain unmasked values
        history = [
            {"at": log.at, "by": name, "action": log.action, "details": log.details}
            for log, name in db.execute(
                select(AuditLog, User.full_name).outerjoin(User, User.id == AuditLog.user_id)
                .where(AuditLog.entity_type == "person", AuditLog.entity_id == person_id)
                .order_by(AuditLog.id.desc()).limit(50))]
    return {
        "person": person_out(person, user),
        "activities": [
            {"id": a.id, "kind": a.kind, "title": a.title, "organiser": a.organiser,
             "event_date": a.event_date, "result": a.result} for a in events],
        "history": history,
    }


def _values(person: Person) -> dict:
    return {name: getattr(person, name) for name in EDITABLE}


def _jsonable(value):
    return value.isoformat() if hasattr(value, "isoformat") else value


@router.post("", status_code=201)
def create(data: PersonCreate, db: DB, user: Editor):
    person_type = validate_placement(db, user, data)
    values = data.model_dump(include=set(EDITABLE))
    values["attributes"] = clean_attributes(person_type, data.attributes)
    if not data.confirm_not_duplicate:
        matches = duplicates.matches_in_scope(db, user, values)
        if matches:
            raise HTTPException(409, {
                "code": "possible_duplicates",
                "message": "This person may already be in the register.",
                "matches": [
                    {"id": p.id, "full_name": p.full_name, "person_code": p.person_code,
                     "organization": p.organization.name, "department": p.department.name,
                     "score": score, "reasons": reasons} for p, score, reasons in matches]})
    org = db.get(Organization, data.organization_id)
    number = db.scalar(text("select nextval('person_code_seq')"))
    person = Person(**values, person_code=f"{org.code}-{number:06d}")
    db.add(person)
    db.flush()
    audit.record(db, user, "create", "person", person.id, organization_id=org.id,
                 name=person.full_name, code=person.person_code)
    duplicates.refresh_person(db, person)  # pairs added anyway still go to the review list
    db.commit()
    return person_out(get_visible_person(db, user, person.id), user)


@router.put("/{person_id}")
def update(person_id: int, data: PersonUpdate, db: DB, user: Editor):
    person = get_visible_person(db, user, person_id, lock=True)
    if person.version != data.version:
        # Someone saved in between. Send their version back so the user can compare.
        raise HTTPException(409, {
            "code": "version_conflict",
            "message": "Someone else changed this record after you opened it.",
            "current": person_out(person, user) | {"updated_at": person.updated_at.isoformat(),
                                                   "created_at": person.created_at.isoformat(),
                                                   "joined_on": _jsonable(person.joined_on)},
        })
    person_type = validate_placement(db, user, data)
    before = _values(person)
    after = data.model_dump(include=set(EDITABLE))
    after["attributes"] = clean_attributes(person_type, data.attributes)
    changes = {
        k: {"from": _jsonable(before[k]), "to": _jsonable(after[k])}
        for k in EDITABLE if before[k] != after[k]}
    if changes:
        for key in changes:
            setattr(person, key, after[key])
        person.version += 1
        person.updated_at = func.now()
        audit.record(db, user, "update", "person", person.id,
                     organization_id=person.organization_id, changes=changes)
        if changes.keys() & {"full_name", "phone", "date_of_birth", "email"}:
            duplicates.refresh_person(db, person)
    db.commit()
    db.refresh(person)
    return person_out(person, user)


@router.post("/{person_id}/activities", status_code=201)
def add_activity(person_id: int, data: ActivityIn, db: DB, user: Editor):
    person = get_visible_person(db, user, person_id, lock=True)
    new_id = db.scalar(
        insert(Activity).values(person_id=person_id, created_by=user.id, **data.model_dump())
        .on_conflict_do_nothing().returning(Activity.id))
    if new_id is None:
        raise HTTPException(409, "This event is already recorded for this person")
    person.updated_at = func.now()
    audit.record(db, user, "add_activity", "person", person_id, organization_id=person.organization_id,
                 kind=data.kind, title=data.title, event_date=data.event_date.isoformat())
    db.commit()
    return {"id": new_id}


@router.post("/bulk-activity", status_code=201)
def bulk_activity(data: BulkActivityIn, db: DB, user: Editor):
    ids = db.scalars(
        selected_persons(db, user, data.selection).with_only_columns(Person.id)
    ).all()
    if not ids:
        raise HTTPException(422, "No people matched your selection")
    payload = data.activity.model_dump()
    rows = [{"person_id": pid, "created_by": user.id, **payload} for pid in ids]
    inserted = db.scalars(
        insert(Activity).on_conflict_do_nothing().returning(Activity.id), rows
    ).all()
    db.execute(
        sql_update(Person).where(Person.id.in_(ids)).values(updated_at=func.now())
        .execution_options(synchronize_session=False)
    )
    audit.record(
        db, user, "bulk_activity", "person", organization_id=user.organization_id,
        selected=len(ids), added=len(inserted), kind=data.activity.kind,
        title=data.activity.title, event_date=data.activity.event_date.isoformat(),
    )
    db.commit()
    return {"selected": len(ids), "added": len(inserted)}


@router.post("/bulk-status")
def bulk_status(data: BulkStatusIn, db: DB, user: Editor):
    ids = db.scalars(
        selected_persons(db, user, data.selection).with_only_columns(Person.id)
    ).all()
    if not ids:
        raise HTTPException(422, "No people matched your selection")
    updated = db.execute(
        sql_update(Person)
        .where(Person.id.in_(ids), Person.status != data.status)
        .values(status=data.status, version=Person.version + 1, updated_at=func.now())
        .execution_options(synchronize_session=False)
    ).rowcount
    audit.record(
        db, user, "bulk_status", "person", organization_id=user.organization_id,
        selected=len(ids), updated=updated, status=data.status,
    )
    db.commit()
    return {"selected": len(ids), "updated": updated, "status": data.status}
