from fastapi import APIRouter, HTTPException
from pydantic import Field, field_validator
from sqlalchemy import delete, func, select, true
from sqlalchemy.dialects.postgresql import insert

from ..deps import DB, Editor
from ..models import EmailTemplate
from ..schemas import Strict

router = APIRouter(prefix="/email-templates", tags=["e-mail"])
MAX_TEMPLATES = 50


class TemplateIn(Strict):
    name: str = Field(min_length=1, max_length=100)
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=20_000)

    @field_validator("subject")
    @classmethod
    def one_line(cls, value: str) -> str:
        if any(ord(c) < 32 for c in value):
            raise ValueError("must be a single line")
        return value


def _template_out(t: EmailTemplate) -> dict:
    return {
        "id": t.id,
        "name": t.name,
        "subject": t.subject,
        "body": t.body,
        "created_at": t.created_at,
        "updated_at": t.updated_at,
    }


@router.get("")
def list_templates(db: DB, user: Editor):
    scope = (
        true()
        if user.role == "super_admin"
        else (EmailTemplate.user_id == user.id) | (EmailTemplate.organization_id == user.organization_id)
    )
    rows = db.scalars(select(EmailTemplate).where(scope).order_by(EmailTemplate.name))
    return [_template_out(t) for t in rows]


@router.post("", status_code=201)
def save_template(data: TemplateIn, db: DB, user: Editor):
    if db.scalar(select(func.count()).where(EmailTemplate.user_id == user.id)) >= MAX_TEMPLATES:
        raise HTTPException(422, f"You can keep up to {MAX_TEMPLATES} email templates")
    new_id = db.scalar(
        insert(EmailTemplate)
        .values(
            user_id=user.id,
            organization_id=user.organization_id,
            name=data.name,
            subject=data.subject,
            body=data.body,
        )
        .on_conflict_do_update(
            constraint="uq_email_template_name",
            set_={"subject": data.subject, "body": data.body, "updated_at": func.now()},
        )
        .returning(EmailTemplate.id)
    )
    db.commit()
    return _template_out(db.get(EmailTemplate, new_id))


@router.delete("/{template_id}", status_code=204)
def delete_template(template_id: int, db: DB, user: Editor):
    row = db.get(EmailTemplate, template_id)
    if row is None or (user.role != "super_admin" and row.user_id != user.id):
        raise HTTPException(404, "Template not found")
    db.execute(delete(EmailTemplate).where(EmailTemplate.id == template_id))
    db.commit()
