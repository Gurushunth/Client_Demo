from collections.abc import Iterator
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import Field
from sqlalchemy import func, select, true, update

from ..db import SessionLocal
from ..deps import DB, CurrentUser
from ..models import ExportLog, Organization, User
from ..schemas import Selection, Strict
from ..scope import is_masked
from ..services import audit
from ..services.exporter import (
    PDF_MAX_COLUMNS, PDF_MAX_ROWS, available_columns, csv_chunks, json_chunks, pdf_chunks, read_rows,
    xlsx_chunks,
)
from ..services.people import selected_persons

router = APIRouter(prefix="/exports", tags=["exports"])

MEDIA_TYPES = {
    "csv": "text/csv; charset=utf-8",
    "json": "application/json",
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


class ExportIn(Strict):
    selection: Selection
    format: Literal["csv", "xlsx", "json", "pdf"]
    columns: list[str] | None = Field(None, min_length=1, max_length=100)  # None = every column


def finish(log_id: int, status: str, rows: int) -> None:
    with SessionLocal() as db:
        db.execute(update(ExportLog).where(ExportLog.id == log_id)
                   .values(status=status, row_count=rows, finished_at=func.now()))
        db.commit()


@router.post("")
def export(data: ExportIn, db: DB, user: CurrentUser):
    known = available_columns(db)
    columns = data.columns or list(known)
    if unknown := set(columns) - set(known):
        raise HTTPException(422, f"Unknown columns: {', '.join(sorted(unknown))}")
    if data.format == "pdf":
        columns = columns[:PDF_MAX_COLUMNS]
    statement = selected_persons(db, user, data.selection)
    total = db.scalar(select(func.count()).select_from(statement.subquery()))
    if total == 0:
        raise HTTPException(422, "There is nobody to export")
    if data.format == "pdf" and total > PDF_MAX_ROWS:
        raise HTTPException(
            422, f"PDF is limited to {PDF_MAX_ROWS:,} rows and this selection has {total:,}. "
                 "Use CSV or Excel, or narrow the filters.")
    log = ExportLog(
        user_id=user.id, organization_id=user.organization_id, format=data.format, columns=columns,
        filters=data.selection.model_dump(exclude_none=True, exclude_defaults=True, mode="json"),
        masked=is_masked(user))
    db.add(log)
    db.flush()
    audit.record(db, user, "export", "export", log.id, format=data.format, rows=total)
    db.commit()

    def stream() -> Iterator[bytes]:
        # A session of its own: it has to stay open until the last byte is sent.
        done = 0

        def counted(rows):
            nonlocal done
            for row in rows:
                done += 1
                yield row

        status = "interrupted"
        try:
            with SessionLocal() as own:
                rows = counted(read_rows(own, user, selected_persons(own, user, data.selection), columns))
                labels = [known[c] for c in columns]
                if data.format == "csv":
                    yield from csv_chunks(labels, rows)
                elif data.format == "json":
                    yield from json_chunks(columns, rows)
                elif data.format == "xlsx":
                    yield from xlsx_chunks(labels, rows)
                else:
                    yield from pdf_chunks(labels, rows, user.email)
            status = "completed"
        finally:
            finish(log.id, status, done)

    name = f"people-{datetime.now():%Y%m%d-%H%M%S}.{data.format}"
    return StreamingResponse(stream(), media_type=MEDIA_TYPES[data.format], headers={
        "Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store",
        "X-Row-Count": str(total)})


@router.get("")
def export_log(db: DB, user: CurrentUser, page: int = 1):
    """Admins see the exports made in their scope, everyone else their own."""
    size = 50
    scope = {"super_admin": true(), "org_admin": ExportLog.organization_id == user.organization_id}.get(
        user.role, ExportLog.user_id == user.id)
    rows = db.execute(
        select(ExportLog, User.email, Organization.name)
        .join(User, User.id == ExportLog.user_id)
        .outerjoin(Organization, Organization.id == ExportLog.organization_id)
        .where(scope).order_by(ExportLog.id.desc()).limit(size).offset((max(page, 1) - 1) * size))
    return {
        "total": db.scalar(select(func.count()).select_from(ExportLog).where(scope)), "page_size": size,
        "rows": [
            {"id": log.id, "at": log.created_at, "by": email, "organization": org, "format": log.format,
             "columns": len(log.columns), "filters": log.filters, "masked": log.masked,
             "status": log.status, "rows": log.row_count} for log, email, org in rows],
    }
