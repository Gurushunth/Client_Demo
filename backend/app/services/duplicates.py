"""Finding records that may be the same person, and merging them.

Comparing everyone with everyone would be 3.6 billion comparisons for 85,000
people. Only people who share a phone number or a date of birth are compared,
which the indexes on those columns make cheap.

    score = 0.45 x name similarity + 0.25 same phone + 0.20 same birth date + 0.10 same e-mail

A pair is worth a look from 0.60. Family members who share a phone and e-mail
but have different birth dates normally stay below that.
"""

from typing import Any

from fastapi import HTTPException
from sqlalchemy import and_, delete, func, or_, select, text, update
from sqlalchemy.orm import Session, aliased

from ..models import Activity, DuplicatePair, Person, User
from ..scope import person_scope, visible_persons
from . import audit

THRESHOLD = 0.6

SCORES = """
    similarity(lower(a.full_name), lower(b.full_name)) as name,
    coalesce(a.phone = b.phone, false) as phone,
    coalesce(a.date_of_birth = b.date_of_birth, false) as birth,
    coalesce(lower(a.email) = lower(b.email), false) as email
"""
TOTAL = "0.45 * name + 0.25 * phone::int + 0.20 * birth::int + 0.10 * email::int"
RESULT = f"""
    select a_id, b_id, round(({TOTAL})::numeric, 3) as score,
           jsonb_build_object('name', round(name::numeric, 2), 'phone', phone, 'birth', birth, 'email', email) as reasons
    from scored where {TOTAL} >= {THRESHOLD}
"""

ALL_PAIRS = f"""
    with candidates as (
        select a.id as a_id, b.id as b_id from persons a join persons b on a.phone = b.phone and a.id < b.id
        where a.deleted_at is null and b.deleted_at is null
        union
        select a.id, b.id from persons a join persons b on a.date_of_birth = b.date_of_birth and a.id < b.id
        where a.deleted_at is null and b.deleted_at is null
    ), scored as (
        select a.id as a_id, b.id as b_id, {SCORES}
        from candidates c join persons a on a.id = c.a_id join persons b on b.id = c.b_id
    ) {RESULT}
"""

# The same scoring for one (possibly not yet saved) person.
ONE_PERSON = f"""
    with a as (
        select cast(:id as bigint) as id, cast(:full_name as text) as full_name, cast(:phone as text) as phone,
               cast(:date_of_birth as date) as date_of_birth, cast(:email as text) as email
    ), candidates as (
        select id from persons where phone = :phone and deleted_at is null
        union select id from persons where date_of_birth = :date_of_birth and deleted_at is null
    ), scored as (
        select a.id as a_id, b.id as b_id, {SCORES}
        from candidates c join persons b on b.id = c.id cross join a where b.id is distinct from a.id
    ) {RESULT}
"""


def scan_all(db: Session) -> int:
    """Refresh the review list. Decisions people already made are kept."""
    db.execute(text(f"create temp table found on commit drop as {ALL_PAIRS}"))
    db.execute(text("""
        delete from duplicate_pairs p where status = 'pending'
        and not exists (select 1 from found f where f.a_id = p.person_a_id and f.b_id = p.person_b_id)"""))
    db.execute(text("""
        insert into duplicate_pairs (person_a_id, person_b_id, score, reasons, status)
        select a_id, b_id, score, reasons, 'pending' from found
        on conflict on constraint uq_pair do update set score = excluded.score, reasons = excluded.reasons
        where duplicate_pairs.status = 'pending'"""))
    return db.scalar(select(func.count()).where(DuplicatePair.status == "pending"))


def _candidates(db: Session, person_id: int | None, values: dict[str, Any]) -> list:
    keys = ("full_name", "phone", "date_of_birth", "email")
    return db.execute(text(ONE_PERSON), {"id": person_id} | {k: values[k] for k in keys}).all()


def matches_in_scope(db: Session, user: User, values: dict[str, Any]) -> list[tuple[Person, float, dict]]:
    """Likely duplicates of a new record, limited to people the user may see anyway."""
    found = {row.b_id: row for row in _candidates(db, None, values)}
    if not found:
        return []
    people = db.scalars(visible_persons(user).where(Person.id.in_(found)))
    matches = [(p, float(found[p.id].score), found[p.id].reasons) for p in people]
    return sorted(matches, key=lambda m: -m[1])[:10]


def refresh_person(db: Session, person: Person) -> None:
    """Re-check one person after a change, including against other organisations."""
    db.flush()
    db.execute(delete(DuplicatePair).where(
        DuplicatePair.status == "pending",
        or_(DuplicatePair.person_a_id == person.id, DuplicatePair.person_b_id == person.id)))
    values = {k: getattr(person, k) for k in ("full_name", "phone", "date_of_birth", "email")}
    for row in _candidates(db, person.id, values):
        db.execute(text("""
            insert into duplicate_pairs (person_a_id, person_b_id, score, reasons, status)
            select least(p.id, :other), greatest(p.id, :other), :score, r.reasons, 'pending'
            from persons p, (select jsonb_build_object('name', cast(:name as numeric), 'phone', cast(:phone as boolean),
                'birth', cast(:birth as boolean), 'email', cast(:email as boolean)) as reasons) r
            where p.id = :me on conflict on constraint uq_pair do nothing"""),
            {"me": person.id, "other": row.b_id, "score": row.score, **row.reasons})


A, B = aliased(Person), aliased(Person)


def visible_pairs(user: User):
    """A pair is shown only to someone who may see both people."""
    return (
        select(DuplicatePair, A, B)
        .join(A, A.id == DuplicatePair.person_a_id).join(B, B.id == DuplicatePair.person_b_id)
        .where(person_scope(user, A), person_scope(user, B), DuplicatePair.status == "pending",
               A.deleted_at.is_(None), B.deleted_at.is_(None)))


def get_pair(db: Session, user: User, pair_id: int) -> tuple[DuplicatePair, Person, Person]:
    row = db.execute(visible_pairs(user).where(DuplicatePair.id == pair_id)).first()
    if row is None:
        raise HTTPException(404, "This pair was already reviewed, or is outside your scope")
    return row.tuple()


MERGEABLE = ("full_name", "email", "phone", "date_of_birth", "gender", "address", "city", "status", "joined_on")


def _plain(value: Any) -> Any:
    return value.isoformat() if hasattr(value, "isoformat") else value


def merge(db: Session, user: User, pair_id: int, survivor_id: int, versions: dict[int, int],
          take: list[str]) -> dict[str, int]:
    """Keep one record, move the other's activities to it and soft-delete the other."""
    pair, _, _ = get_pair(db, user, pair_id)
    ids = sorted((pair.person_a_id, pair.person_b_id))
    if survivor_id not in ids:
        raise HTTPException(422, "The record to keep must be one of the two")
    people = {p.id: p for p in db.scalars(
        select(Person).where(Person.id.in_(ids)).order_by(Person.id).with_for_update()
        .execution_options(populate_existing=True))}
    if any(p.deleted_at or versions.get(p.id) != p.version for p in people.values()):
        raise HTTPException(409, "One of the records changed while you were reviewing. Reload and compare again.")
    keep = people[survivor_id]
    drop = people[next(i for i in ids if i != survivor_id)]

    changes: dict[str, dict] = {}
    attributes = {**drop.attributes, **keep.attributes}  # fill gaps, the kept record wins
    for name in take:
        if name in MERGEABLE:
            before, after = getattr(keep, name), getattr(drop, name)
            if before != after:
                changes[name] = {"from": _plain(before), "to": _plain(after)}
                setattr(keep, name, after)
        elif name.startswith("attributes.") and name.removeprefix("attributes.") in drop.attributes:
            key = name.removeprefix("attributes.")
            attributes[key] = drop.attributes[key]
        else:
            raise HTTPException(422, f"Unknown field: {name}")
    if keep.person_type != drop.person_type:  # different types have different fields
        attributes = keep.attributes
    if attributes != keep.attributes:
        changes["attributes"] = {"from": keep.attributes, "to": attributes}
        keep.attributes = attributes

    other = aliased(Activity)
    same_event = select(other.id).where(
        other.person_id == keep.id, other.kind == Activity.kind,
        func.lower(other.title) == func.lower(Activity.title), other.event_date == Activity.event_date).exists()
    moved_ids = db.scalars(
        update(Activity).where(Activity.person_id == drop.id, ~same_event).values(person_id=keep.id)
        .returning(Activity.id).execution_options(synchronize_session=False)).all()
    moved = len(moved_ids)
    # The same event on both records: the database allows it once per person, so the
    # second copy stays on the merged record and is listed in the audit log.
    repeated = [
        {"kind": a.kind, "title": a.title, "event_date": a.event_date.isoformat(), "result": a.result}
        for a in db.scalars(select(Activity).where(Activity.person_id == drop.id))]

    keep.version += 1
    keep.updated_at = func.now()
    drop.version += 1
    drop.deleted_at = func.now()
    drop.merged_into_id = keep.id
    pair.status, pair.reviewed_by, pair.reviewed_at = "merged", user.id, func.now()
    db.execute(delete(DuplicatePair).where(and_(
        DuplicatePair.status == "pending", DuplicatePair.id != pair.id,
        or_(DuplicatePair.person_a_id == drop.id, DuplicatePair.person_b_id == drop.id))))
    refresh_person(db, keep)
    audit.record(
        db, user, "merge", "person", keep.id, organization_id=keep.organization_id,
        merged_id=drop.id, merged_code=drop.person_code, merged_name=drop.full_name, changes=changes,
        activities_moved=moved, moved_activity_ids=sorted(moved_ids), activities_already_present=repeated,
        merged_record={k: _plain(getattr(drop, k)) for k in MERGEABLE} | {"attributes": drop.attributes})


def undo_merge(db: Session, user: User, audit_id: int) -> dict[str, Any]:
    """Restore a soft-deleted merged person, revert kept-record changes, and move activities back."""
    from datetime import date as _date
    from ..models import AuditLog

    log = db.get(AuditLog, audit_id)
    if log is None or log.action != "merge" or log.entity_type != "person":
        raise HTTPException(404, "Merge record not found")
    if user.role != "super_admin" and log.organization_id != user.organization_id:
        raise HTTPException(404, "Merge record not found")

    details = log.details or {}
    keep_id = log.entity_id
    drop_id = details.get("merged_id")
    if not keep_id or not drop_id:
        raise HTTPException(422, "This merge entry cannot be undone automatically")

    people = {p.id: p for p in db.scalars(
        select(Person).where(Person.id.in_([keep_id, drop_id])).order_by(Person.id).with_for_update()
        .execution_options(populate_existing=True))}
    keep = people.get(keep_id)
    drop = people.get(drop_id)
    if not keep or not drop:
        raise HTTPException(404, "Merged records not found")
    if drop.deleted_at is None or drop.merged_into_id != keep.id:
        raise HTTPException(409, "This merge has already been undone")

    # Restore the soft-deleted person
    drop.deleted_at = None
    drop.merged_into_id = None
    drop.version += 1
    drop.updated_at = func.now()

    # Revert changes made to the kept person
    changes = details.get("changes") or {}
    for field_name, diff in changes.items():
        if field_name == "attributes":
            keep.attributes = diff.get("from", {})
        elif field_name in MERGEABLE:
            val = diff.get("from")
            if field_name in ("date_of_birth", "joined_on") and isinstance(val, str):
                val = _date.fromisoformat(val)
            setattr(keep, field_name, val)
    if changes:
        keep.version += 1
        keep.updated_at = func.now()

    # Move activities back to the restored person
    moved_ids = details.get("moved_activity_ids") or []
    moved_back = 0
    if moved_ids:
        moved_back = db.execute(
            update(Activity).where(Activity.id.in_(moved_ids), Activity.person_id == keep.id)
            .values(person_id=drop.id).execution_options(synchronize_session=False)
        ).rowcount

    # Restore the DuplicatePair to pending if it exists
    a_id, b_id = sorted((keep.id, drop.id))
    db.execute(
        update(DuplicatePair)
        .where(DuplicatePair.person_a_id == a_id, DuplicatePair.person_b_id == b_id, DuplicatePair.status == "merged")
        .values(status="pending", reviewed_by=None, reviewed_at=None)
    )

    refresh_person(db, keep)
    refresh_person(db, drop)
    audit.record(
        db, user, "undo_merge", "person", keep.id, organization_id=keep.organization_id,
        restored_id=drop.id, restored_code=drop.person_code, restored_name=drop.full_name,
        activities_restored=moved_back, source_audit_id=audit_id,
    )
    return {"restored_id": drop.id, "restored_code": drop.person_code, "restored_name": drop.full_name,
            "activities_restored": moved_back}
    return {"survivor_id": keep.id, "activities_moved": moved, "activities_already_present": len(repeated)}


def dismiss(db: Session, user: User, pair_id: int) -> None:
    pair, a, _ = get_pair(db, user, pair_id)
    pair.status, pair.reviewed_by, pair.reviewed_at = "dismissed", user.id, func.now()
    audit.record(db, user, "dismiss_duplicate", "person", a.id, organization_id=a.organization_id,
                 other_id=pair.person_b_id)
