from fastapi import APIRouter, HTTPException
from sqlalchemy import func, select, text

from ..deps import DB, Admin
from ..models import Activity, DuplicatePair
from ..schemas import Strict
from ..services import duplicates
from ..services.people import person_out

router = APIRouter(prefix="/duplicates", tags=["duplicates"])


class MergeIn(Strict):
    survivor_id: int
    versions: dict[int, int]
    take_from_other: list[str] = []


@router.get("")
def pending(db: DB, user: Admin, page: int = 1, strong_only: bool = False):
    size = 20
    query = duplicates.visible_pairs(user)
    if strong_only:
        query = query.where(DuplicatePair.score >= 0.85)
    total = db.scalar(select(func.count()).select_from(query.with_only_columns(DuplicatePair.id).subquery()))
    rows = db.execute(
        query.order_by(DuplicatePair.score.desc(), DuplicatePair.id).limit(size).offset((max(page, 1) - 1) * size))
    return {"total": total, "page_size": size, "rows": [
        {"id": pair.id, "score": pair.score, "reasons": pair.reasons,
         "a": {"name": a.full_name, "code": a.person_code, "organization": a.organization.name, "city": a.city},
         "b": {"name": b.full_name, "code": b.person_code, "organization": b.organization.name, "city": b.city}}
        for pair, a, b in rows]}


@router.post("/scan")
def scan(db: DB, user: Admin):
    if user.role != "super_admin":
        raise HTTPException(403, "Only a super admin can scan the whole district")
    if not db.scalar(text("select pg_try_advisory_xact_lock(8421)")):
        raise HTTPException(409, "A scan is already running")
    count = duplicates.scan_all(db)
    db.commit()
    return {"pending": count}


@router.get("/{pair_id}")
def compare(pair_id: int, db: DB, user: Admin):
    pair, a, b = duplicates.get_pair(db, user, pair_id)
    events: dict[int, list] = {a.id: [], b.id: []}
    for e in db.scalars(select(Activity).where(Activity.person_id.in_(events)).order_by(Activity.event_date.desc())):
        events[e.person_id].append(
            {"id": e.id, "kind": e.kind, "title": e.title, "event_date": e.event_date, "result": e.result,
             "organiser": e.organiser})
    return {"id": pair.id, "score": pair.score, "reasons": pair.reasons,
            "people": [person_out(p, user) | {"activities": events[p.id]} for p in (a, b)]}


@router.post("/{pair_id}/merge")
def merge(pair_id: int, data: MergeIn, db: DB, user: Admin):
    result = duplicates.merge(db, user, pair_id, data.survivor_id, data.versions, data.take_from_other)
    db.commit()
    return result


@router.post("/{pair_id}/dismiss", status_code=204)
def dismiss(pair_id: int, db: DB, user: Admin):
    duplicates.dismiss(db, user, pair_id)
    db.commit()


@router.post("/undo/{audit_id}")
def undo_merge(audit_id: int, db: DB, user: Admin):
    result = duplicates.undo_merge(db, user, audit_id)
    db.commit()
    return result
