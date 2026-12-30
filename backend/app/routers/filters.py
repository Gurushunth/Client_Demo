from fastapi import APIRouter, HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from ..deps import DB, CurrentUser
from ..models import SavedFilter
from ..schemas import SavedFilterIn, SmartIn
from ..services.smart import understand

router = APIRouter(tags=["filters"])
MAX_SAVED = 50


@router.post("/smart-search")
def smart_search(data: SmartIn, db: DB, user: CurrentUser):
    return understand(db, user, data.text)


@router.get("/saved-filters")
def list_saved(db: DB, user: CurrentUser):
    rows = db.scalars(select(SavedFilter).where(SavedFilter.user_id == user.id).order_by(SavedFilter.name))
    return [{"id": r.id, "name": r.name, "filters": r.filters} for r in rows]


@router.post("/saved-filters", status_code=201)
def save(data: SavedFilterIn, db: DB, user: CurrentUser):
    """Saving under an existing name replaces that filter."""
    if db.scalar(select(func.count()).where(SavedFilter.user_id == user.id)) >= MAX_SAVED:
        raise HTTPException(422, f"You can keep up to {MAX_SAVED} saved filters")
    filters = data.filters.model_dump(exclude_defaults=True, mode="json")
    new_id = db.scalar(
        insert(SavedFilter).values(user_id=user.id, name=data.name, filters=filters)
        .on_conflict_do_update(constraint="uq_saved_filter_name", set_={"filters": filters})
        .returning(SavedFilter.id))
    db.commit()
    return {"id": new_id, "name": data.name, "filters": filters}


@router.delete("/saved-filters/{filter_id}", status_code=204)
def remove(filter_id: int, db: DB, user: CurrentUser):
    db.execute(delete(SavedFilter).where(SavedFilter.id == filter_id, SavedFilter.user_id == user.id))
    db.commit()
