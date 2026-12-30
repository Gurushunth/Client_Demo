"""Sends what is in the outbox.

A delivery moves queued -> sending -> sent. The move to "sending" is committed
before the mail server is contacted. So if this process dies in between, the row
is still "sending" afterwards, nobody can know whether the message went out, and
it is handed to a person for review. It is never sent again automatically.

Several workers can run at once: a row being claimed is locked, others skip it.
"""

import logging
import signal
import smtplib
import threading
import uuid
from datetime import timedelta
from email.message import EmailMessage
from email.utils import formatdate

from sqlalchemy import func, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .config import get_settings
from .db import SessionLocal
from .models import EmailCampaign, EmailDelivery, Organization, Person

log = logging.getLogger("worker")

SMTP_TIMEOUT = 20
LEASE_SECONDS = 60  # must be longer than one delivery can take
MAX_ATTEMPTS = 5
IDLE_SECONDS = 1


class NotSent(Exception):
    """The server certainly does not have the message. Safe to try again."""


class Rejected(Exception):
    """The server refused it for good."""


class Unknown(Exception):
    """The connection broke after the content was sent. It may have been delivered."""


def claim(db: Session) -> EmailDelivery | None:
    row = db.scalar(
        select(EmailDelivery)
        .where(EmailDelivery.status == "queued", EmailDelivery.next_attempt_at <= func.now())
        .order_by(EmailDelivery.next_attempt_at, EmailDelivery.id)
        .limit(1).with_for_update(skip_locked=True))
    if row is None:
        db.rollback()
        return None
    row.status = "sending"
    row.locked_at = func.now()
    row.attempts += 1
    row.claim_token = str(uuid.uuid4())
    db.commit()
    return row


def flag_interrupted(db: Session) -> int:
    """Rows stuck in "sending" belong to a worker that died. Their fate is unknown."""
    count = db.execute(
        update(EmailDelivery)
        .where(EmailDelivery.status == "sending",
               EmailDelivery.locked_at < func.now() - timedelta(seconds=LEASE_SECONDS))
        .values(status="needs_review",
                last_error="The worker stopped while sending. The message may or may not have arrived.")
    ).rowcount
    db.commit()
    return count


def build_message(
    delivery: EmailDelivery, campaign: EmailCampaign, person: Person, organisation: str, department: str = ""
) -> EmailMessage:
    def fill(value: str) -> str:
        return (
            value.replace("{{full_name}}", person.full_name)
            .replace("{{organisation}}", organisation)
            .replace("{{department}}", department)
            .replace("{{city}}", person.city)
            .replace("{{person_type}}", person.person_type)
            .replace("{{person_code}}", person.person_code)
            .replace("{name}", person.full_name)
            .replace("{organisation}", organisation)
        )

    message = EmailMessage()
    message["From"] = get_settings().smtp_from
    message["To"] = delivery.email
    message["Subject"] = fill(campaign.subject)
    message["Date"] = formatdate(localtime=False)
    # Fixed per delivery, so a copy can be looked up on the mail server.
    message["Message-ID"] = f"<campaign-{campaign.id}.delivery-{delivery.id}@portal.example.com>"
    message.set_content(fill(campaign.body))
    return message


class Mailer:
    """Keeps one SMTP connection open and tells the three kinds of failure apart."""

    def __init__(self) -> None:
        self.smtp: smtplib.SMTP | None = None

    def close(self) -> None:
        if self.smtp:
            try:
                self.smtp.close()
            finally:
                self.smtp = None

    def _connection(self) -> smtplib.SMTP:
        if self.smtp:
            try:
                if self.smtp.rset()[0] == 250:
                    return self.smtp
            except (smtplib.SMTPException, OSError):
                pass
            self.close()
        settings = get_settings()
        self.smtp = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=SMTP_TIMEOUT)
        self.smtp.ehlo()
        return self.smtp

    def send(self, message: EmailMessage) -> None:
        sender = get_settings().smtp_from.rpartition("<")[2].rstrip(">")
        try:
            smtp = self._connection()
            for code, reply in (smtp.mail(sender), smtp.rcpt(message["To"])):
                self._check(code, reply)
        except (smtplib.SMTPException, OSError) as error:
            self.close()
            raise NotSent(str(error)) from error
        try:
            code, reply = smtp.data(message.as_bytes())
        except smtplib.SMTPDataError as error:  # refused before any content was sent
            code, reply = error.smtp_code, error.smtp_error
        except (smtplib.SMTPException, OSError) as error:
            self.close()
            raise Unknown(str(error)) from error
        self._check(code, reply)

    @staticmethod
    def _check(code: int, reply: bytes) -> None:
        if 200 <= code < 300:
            return
        text = f"{code} {reply.decode(errors='replace')}"
        raise (Rejected if code >= 500 else NotSent)(text)


def finish(db: Session, delivery: EmailDelivery, **values) -> None:
    """Only the worker that holds the claim may record the outcome."""
    db.execute(update(EmailDelivery)
               .where(EmailDelivery.id == delivery.id, EmailDelivery.claim_token == delivery.claim_token)
               .values(**values))
    db.commit()


def process_one(db: Session, mailer: Mailer) -> bool:
    delivery = claim(db)
    if delivery is None:
        return False
    campaign = db.get(EmailCampaign, delivery.campaign_id)
    person = db.get(Person, delivery.person_id)
    organisation = db.get(Organization, person.organization_id).name
    department = db.get(Organization, person.department_id).name
    message = build_message(delivery, campaign, person, organisation, department)
    db.commit()  # no open transaction while talking to the mail server
    try:
        mailer.send(message)
    except NotSent as error:
        if delivery.attempts >= MAX_ATTEMPTS:
            finish(db, delivery, status="failed", last_error=str(error)[:500])
        else:
            wait = timedelta(seconds=5 * 2 ** delivery.attempts)
            finish(db, delivery, status="queued", next_attempt_at=func.now() + wait, last_error=str(error)[:500])
    except Rejected as error:
        finish(db, delivery, status="failed", last_error=str(error)[:500])
    except Unknown as error:
        finish(db, delivery, status="needs_review",
               last_error=f"Connection lost while sending ({error}). It may have arrived."[:500])
    else:
        finish(db, delivery, status="sent", sent_at=func.now(), last_error=None)
    return True


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    stop = threading.Event()
    for name in (signal.SIGTERM, signal.SIGINT):  # finish the current message, then leave
        signal.signal(name, lambda *_: stop.set())
    mailer = Mailer()
    sent = 0
    log.info("started")
    while not stop.is_set():
        try:
            with SessionLocal() as db:
                if flagged := flag_interrupted(db):
                    log.warning("%s interrupted deliveries need review", flagged)
                for _ in range(500):
                    if stop.is_set() or not process_one(db, mailer):
                        break
                    sent += 1
                    db.expunge_all()
        except SQLAlchemyError:
            log.exception("database problem, trying again")
            stop.wait(5)
        if sent:
            log.info("processed %s deliveries", sent)
            sent = 0
            continue
        stop.wait(IDLE_SECONDS)
    mailer.close()
    log.info("stopped")


if __name__ == "__main__":
    main()
