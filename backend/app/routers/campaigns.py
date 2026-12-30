from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import Field, field_validator
from sqlalchemy import func, select, true, update
from sqlalchemy.dialects.postgresql import insert

from ..deps import DB, Editor
from ..models import EmailCampaign, EmailDelivery, Person, User
from ..schemas import Selection, Strict
from ..services import audit
from ..services.mailer import Audience, build_audience, content_hash, lock_content

router = APIRouter(prefix="/campaigns", tags=["e-mail"])

STATUSES = ("queued", "sending", "sent", "failed", "needs_review")


class PreviewIn(Strict):
    selection: Selection
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=20_000)

    @field_validator("subject")
    @classmethod
    def one_line(cls, value):
        if any(ord(c) < 32 for c in value):
            raise ValueError("must be a single line")
        return value


class CampaignIn(PreviewIn):
    idempotency_key: str = Field(min_length=16, max_length=64)
    expected_count: int
    scheduled_at: datetime | None = None

    @field_validator("scheduled_at")
    @classmethod
    def future_schedule(cls, value: datetime | None):
        if value is not None:
            if value.tzinfo is None:
                value = value.replace(tzinfo=timezone.utc)
            if value <= datetime.now(timezone.utc):
                raise ValueError("scheduled_at must be in the future")
        return value


class ResolveIn(Strict):
    action: Literal["mark_sent", "send_again"]


def preview_out(a: Audience) -> dict:
    return {"selected": a.selected, "no_email": a.no_email, "duplicates_removed": a.duplicates,
            "already_sent": a.already_sent, "will_send": len(a.recipients)}


def campaign_scope(user: User):
    if user.role == "super_admin":
        return true()
    if user.role == "org_admin":
        return EmailCampaign.organization_id == user.organization_id
    return EmailCampaign.created_by == user.id


def campaign_out(campaign: EmailCampaign, sender: str, counts: dict[str, int]) -> dict:
    return {
        "id": campaign.id, "subject": campaign.subject, "body": campaign.body, "sent_by": sender,
        "created_at": campaign.created_at, "scheduled_at": campaign.scheduled_at,
        "selected": campaign.selected_count,
        "duplicates_removed": campaign.duplicate_count, "no_email": campaign.no_email_count,
        "already_sent": campaign.already_sent_count,
        "counts": {s: counts.get(s, 0) for s in STATUSES}, "total": sum(counts.values()),
    }


def get_campaign(db, user: User, campaign_id: int) -> EmailCampaign:
    campaign = db.scalar(select(EmailCampaign).where(EmailCampaign.id == campaign_id, campaign_scope(user)))
    if campaign is None:
        raise HTTPException(404, "Campaign not found")
    return campaign


@router.post("/preview")
def preview(data: PreviewIn, db: DB, user: Editor):
    return preview_out(build_audience(db, user, data.selection, content_hash(data.subject, data.body)))


@router.post("", status_code=201)
def create(data: CampaignIn, db: DB, user: Editor):
    """Write the campaign and its outbox rows in one transaction. The worker does the sending."""
    digest = content_hash(data.subject, data.body)
    lock_content(db, digest)
    existing = db.scalar(select(EmailCampaign).where(
        EmailCampaign.created_by == user.id, EmailCampaign.idempotency_key == data.idempotency_key))
    if existing:  # a double click or a retried request: answer with the first result
        return {"id": existing.id, "repeated": True}
    audience = build_audience(db, user, data.selection, digest)
    if not audience.recipients:
        raise HTTPException(422, "Nobody is left to send to: every address is missing or already has this message")
    if len(audience.recipients) != data.expected_count:
        raise HTTPException(409, {
            "code": "audience_changed", "preview": preview_out(audience),
            "message": "The list changed since the preview. Check the new numbers and send again."})
    campaign = EmailCampaign(
        created_by=user.id, organization_id=user.organization_id, idempotency_key=data.idempotency_key,
        content_hash=digest, subject=data.subject, body=data.body, selected_count=audience.selected,
        duplicate_count=audience.duplicates, no_email_count=audience.no_email,
        already_sent_count=audience.already_sent, scheduled_at=data.scheduled_at)
    db.add(campaign)
    db.flush()
    delivery_base = {"campaign_id": campaign.id, "status": "queued", "attempts": 0}
    if data.scheduled_at is not None:
        delivery_base["next_attempt_at"] = data.scheduled_at
    db.execute(
        insert(EmailDelivery).on_conflict_do_nothing(),
        [delivery_base | {"person_id": p, "email": e} for p, e in audience.recipients])
    audit.record(db, user, "send_email", "campaign", campaign.id, subject=data.subject,
                 **preview_out(audience))
    db.commit()
    return {"id": campaign.id, "repeated": False}


@router.get("")
def list_campaigns(db: DB, user: Editor):
    rows = db.execute(
        select(EmailCampaign, User.email).join(User, User.id == EmailCampaign.created_by)
        .where(campaign_scope(user)).order_by(EmailCampaign.id.desc()).limit(100)).all()
    counts: dict[int, dict[str, int]] = {}
    for campaign_id, status, n in db.execute(
            select(EmailDelivery.campaign_id, EmailDelivery.status, func.count())
            .where(EmailDelivery.campaign_id.in_([c.id for c, _ in rows]))
            .group_by(EmailDelivery.campaign_id, EmailDelivery.status)):
        counts.setdefault(campaign_id, {})[status] = n
    return [campaign_out(c, sender, counts.get(c.id, {})) for c, sender in rows]


@router.get("/{campaign_id}")
def campaign_detail(campaign_id: int, db: DB, user: Editor, status: str | None = None, page: int = 1):
    campaign = get_campaign(db, user, campaign_id)
    counts = dict(db.execute(
        select(EmailDelivery.status, func.count()).where(EmailDelivery.campaign_id == campaign_id)
        .group_by(EmailDelivery.status)).tuples().all())
    size = 50
    query = (
        select(EmailDelivery, Person.full_name, Person.person_code)
        .join(Person, Person.id == EmailDelivery.person_id)
        .where(EmailDelivery.campaign_id == campaign_id))
    if status:
        query = query.where(EmailDelivery.status == status)
    rows = db.execute(query.order_by(EmailDelivery.id).limit(size).offset((max(page, 1) - 1) * size))
    return campaign_out(campaign, db.get(User, campaign.created_by).email, counts) | {
        "page_size": size,
        "deliveries": [
            {"id": d.id, "person_id": d.person_id, "name": name, "code": code, "email": d.email,
             "status": d.status, "attempts": d.attempts, "error": d.last_error, "sent_at": d.sent_at}
            for d, name, code in rows],
    }


@router.post("/{campaign_id}/deliveries/{delivery_id}/resolve", status_code=204)
def resolve(campaign_id: int, delivery_id: int, data: ResolveIn, db: DB, user: Editor):
    """A person decides about an unclear or failed delivery. The program never guesses."""
    get_campaign(db, user, campaign_id)
    values = (
        {"status": "sent", "sent_at": func.now(), "last_error": "Confirmed as delivered by a person"}
        if data.action == "mark_sent" else
        {"status": "queued", "attempts": 0, "next_attempt_at": func.now(), "last_error": None})
    changed = db.execute(
        update(EmailDelivery)
        .where(EmailDelivery.id == delivery_id, EmailDelivery.campaign_id == campaign_id,
               EmailDelivery.status.in_(["needs_review", "failed"]))
        .values(claim_token=None, locked_at=None, **values)).rowcount
    if not changed:
        raise HTTPException(409, "This delivery no longer needs a decision")
    audit.record(db, user, f"delivery_{data.action}", "campaign", campaign_id, delivery_id=delivery_id)
    db.commit()
