from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile

from ..deps import DB, Admin
from ..services.importer import MAX_BYTES, TEMPLATE, check_file, save

router = APIRouter(prefix="/imports", tags=["import"])
MAX_PROBLEMS = 1000
MAX_UPDATES = 100


@router.get("/template")
def template(user: Admin):
    return Response("\ufeff" + ",".join(TEMPLATE) + "\r\n", media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": 'attachment; filename="people-template.csv"'})


@router.post("")
def import_people(
    db: DB, user: Admin, file: Annotated[UploadFile, File()],
    commit: Annotated[bool, Form()] = False, include_possible: Annotated[bool, Form()] = False,
    mode: Annotated[Literal["add", "upsert"], Form()] = "add",
):
    """Checks the file. With commit=true the correct rows are added/updated, all in one transaction."""
    content = file.file.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise HTTPException(413, "The file is larger than 10 MB")
    name = file.filename or ""
    report = check_file(db, user, name, content, include_possible, mode=mode)
    if commit:
        if not report.people and not report.updates:
            raise HTTPException(422, "No row in this file can be imported")
        save(db, user, name, report)
        db.commit()
    return {
        "committed": commit, "mode": mode, "total": report.total,
        "valid": len(report.people), "updates_count": len(report.updates),
        "updates_preview": report.updates_preview[:MAX_UPDATES],
        "rejected": report.total - len(report.people) - len(report.updates),
        "possible_duplicates": report.possible_duplicates,
        "problem_count": len(report.problems), "problems": report.problems[:MAX_PROBLEMS],
    }
