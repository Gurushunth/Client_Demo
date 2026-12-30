"""No address may receive the same message twice, whatever goes wrong."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app import worker
from app.db import SessionLocal
from app.models import EmailCampaign, EmailDelivery, Person


class FakeMailer:
    def __init__(self, fail_with=None):
        self.sent, self.fail_with = [], fail_with

    def send(self, message):
        if self.fail_with:
            raise self.fail_with
        self.sent.append(message["To"].lower())


@pytest.fixture(autouse=True)
def empty_outbox(db):
    db.execute(EmailDelivery.__table__.delete())
    db.commit()


@pytest.fixture
def family(org, person_payload):
    """Three people: two share one address in different spelling, one has none."""
    unique = uuid.uuid4().hex[:8]
    emails = [f"family.{unique}@example.com", f"Family.{unique.upper()}@example.com", None]
    return [
        org.post("/api/persons", json=person_payload(org, full_name=f"Family {i} {unique}", email=e)).json()["id"]
        for i, e in enumerate(emails)]


def message(ids, **extra):
    return {"selection": {"ids": ids}, "subject": "Hello", "body": f"Dear {{name}} {uuid.uuid4()}"} | extra


def send(client, body, count, key=None):
    return client.post("/api/campaigns", json=body | {
        "idempotency_key": key or uuid.uuid4().hex, "expected_count": count})


def run_worker(mailer):
    with SessionLocal() as db:
        while worker.process_one(db, mailer):
            pass


def statuses(db, campaign_id):
    db.expire_all()
    return sorted(db.scalars(select(EmailDelivery.status).where(EmailDelivery.campaign_id == campaign_id)))


def test_preview_explains_the_numbers(org, family):
    assert org.post("/api/campaigns/preview", json=message(family)).json() == {
        "selected": 3, "no_email": 1, "duplicates_removed": 1, "already_sent": 0, "will_send": 1}


def test_the_database_refuses_a_second_row_for_an_address(org, family, db):
    campaign = send(org, message(family), 1).json()["id"]
    first = db.scalar(select(EmailDelivery).where(EmailDelivery.campaign_id == campaign))
    db.add(EmailDelivery(campaign_id=campaign, person_id=first.person_id, email=first.email.upper(),
                         status="queued", attempts=0))
    with pytest.raises(IntegrityError, match="uq_delivery_campaign_email"):
        db.flush()


def test_double_click_creates_one_campaign(org, family, db):
    body, key = message(family), uuid.uuid4().hex
    with ThreadPoolExecutor(5) as pool:
        answers = list(pool.map(lambda _: send(org, body, 1, key).json(), range(5)))
    assert len({a["id"] for a in answers}) == 1
    assert [a["repeated"] for a in answers].count(False) == 1
    mailer = FakeMailer()
    run_worker(mailer)
    assert len(mailer.sent) == 1


def test_same_message_from_two_tabs_reaches_people_once(org, family):
    body = message(family)
    with ThreadPoolExecutor(2) as pool:
        codes = sorted(pool.map(lambda _: send(org, body, 1).status_code, range(2)))
    assert codes == [201, 422]
    assert org.post("/api/campaigns/preview", json=body).json()["already_sent"] == 1


def test_a_changed_list_must_be_previewed_again(org, family):
    refused = send(org, message(family), 99)
    assert refused.status_code == 409 and refused.json()["detail"]["preview"]["will_send"] == 1


def test_parallel_workers_send_each_message_once(org, search, db):
    ids = [r["id"] for r in search(org)["rows"]]
    body = message(ids)
    count = org.post("/api/campaigns/preview", json=body).json()["will_send"]
    assert count > 50
    campaign = send(org, body, count).json()["id"]
    mailers = [FakeMailer() for _ in range(4)]
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(run_worker, mailers))
    delivered = [address for m in mailers for address in m.sent]
    assert len(delivered) == len(set(delivered)) == count
    assert statuses(db, campaign) == ["sent"] * count


def test_crash_while_sending_is_reviewed_and_not_resent(org, family, db):
    campaign = send(org, message(family), 1).json()["id"]
    with SessionLocal() as crashed:
        assert worker.claim(crashed)  # the process dies here, after claiming
    db.execute(update(EmailDelivery).values(
        locked_at=func.now() - timedelta(seconds=worker.LEASE_SECONDS + 1)))
    db.commit()
    with SessionLocal() as restarted:
        assert worker.flag_interrupted(restarted) == 1
    mailer = FakeMailer()
    run_worker(mailer)
    assert mailer.sent == [] and statuses(db, campaign) == ["needs_review"]
    delivery = db.scalar(select(EmailDelivery.id).where(EmailDelivery.campaign_id == campaign))
    url = f"/api/campaigns/{campaign}/deliveries/{delivery}/resolve"
    assert org.post(url, json={"action": "mark_sent"}).status_code == 204
    assert org.post(url, json={"action": "send_again"}).status_code == 409
    assert statuses(db, campaign) == ["sent"]


@pytest.mark.parametrize("error, expected", [
    (worker.NotSent("connection refused"), "queued"),
    (worker.Rejected("550 no such user"), "failed"),
    (worker.Unknown("timeout after data"), "needs_review"),
])
def test_each_kind_of_failure_is_handled_differently(org, family, db, error, expected):
    campaign = send(org, message(family), 1).json()["id"]
    run_worker(FakeMailer(fail_with=error))
    assert statuses(db, campaign) == [expected]


def test_people_outside_the_scope_are_never_mailed(org, family, db):
    other = db.scalar(select(Person.id).where(
        Person.organization_id != org.me["organization_id"], Person.email.is_not(None)).limit(1))
    assert org.post("/api/campaigns/preview", json=message([*family, other])).json()["selected"] == 3


def test_viewer_cannot_mail_and_campaigns_are_scoped(viewer, dept, super_, family, search):
    assert viewer.post("/api/campaigns/preview", json=message(family)).status_code == 403
    someone = next(r for r in search(super_)["rows"] if r["email"])
    campaign = send(super_, message([someone["id"]]), 1).json()["id"]
    assert dept.get(f"/api/campaigns/{campaign}").status_code == 404


def test_campaign_rows_are_written_together(org, family, db):
    before = db.scalar(select(func.count()).select_from(EmailCampaign))
    send(org, message([family[2]]), 0)
    assert db.scalar(select(func.count()).select_from(EmailCampaign)) == before
