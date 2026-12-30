"""Choosing who gets a message. The rules that stop a second copy live here and in
two unique constraints: (campaign, address) and (sender, idempotency key)."""

import hashlib
from dataclasses import dataclass

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from ..models import EmailCampaign, EmailDelivery, Person, User
from ..schemas import Selection
from .people import selected_persons


@dataclass
class Audience:
    selected: int
    no_email: int
    duplicates: int
    already_sent: int
    recipients: list[tuple[int, str]]  # person id, address


def content_hash(subject: str, body: str) -> str:
    normal = "\0".join(" ".join(part.split()) for part in (subject, body))
    return hashlib.sha256(normal.encode()).hexdigest()


def lock_content(db: Session, digest: str) -> None:
    """Two sends of the same message wait for each other, until the transaction ends."""
    db.execute(text("select pg_advisory_xact_lock(hashtextextended(:digest, 0))"), {"digest": digest})


def build_audience(db: Session, user: User, selection: Selection, digest: str) -> Audience:
    people = db.execute(
        selected_persons(db, user, selection).with_only_columns(Person.id, Person.email).order_by(Person.id)
    ).all()
    # Anyone who already has this exact message, from any earlier campaign.
    received = set(db.scalars(
        select(func.lower(EmailDelivery.email))
        .join(EmailCampaign, EmailCampaign.id == EmailDelivery.campaign_id)
        .where(EmailCampaign.content_hash == digest, EmailDelivery.status != "failed")))
    audience = Audience(len(people), 0, 0, 0, [])
    seen: set[str] = set()
    for person_id, email in people:
        address = (email or "").strip()
        key = address.lower()
        if not address:
            audience.no_email += 1
        elif key in seen:
            audience.duplicates += 1
        else:
            seen.add(key)
            if key in received:
                audience.already_sent += 1
            else:
                audience.recipients.append((person_id, address))
    return audience
