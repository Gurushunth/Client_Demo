import itertools
from datetime import date, timedelta

import pytest
from sqlalchemy import func, select

from app.models import Activity, AuditLog, DuplicatePair, Person

phones = (f"5559{n:06d}" for n in itertools.count(900001))
births = (date(1950, 1, 1) + timedelta(days=n) for n in itertools.count())  # nobody in the seed is this old


@pytest.fixture
def twin_records(org, person_payload, db):
    """The same person entered twice, with one shared and one separate event each."""
    phone = next(phones)
    common = dict(phone=phone, date_of_birth=next(births).isoformat())
    first = org.post("/api/persons", json=person_payload(
        org, full_name="Lakshmi Example", email=f"l{phone}@example.com", attributes={"cgpa": 8}, **common)).json()
    second = org.post("/api/persons", json=person_payload(
        org, full_name="Laxmi Example", city="Erode", attributes={"section": "B"}, confirm_not_duplicate=True,
        **common)).json()
    shared = {"kind": "hackathon", "title": "Shared Event", "event_date": "2026-01-10", "result": "Finalist"}
    for person, title in ((first, "Only first"), (second, "Only second")):
        url = f"/api/persons/{person['id']}/activities"
        assert org.post(url, json=shared).status_code == 201
        assert org.post(url, json=shared | {"title": title}).status_code == 201
    pair = db.scalar(select(DuplicatePair.id).where(
        DuplicatePair.person_a_id == first["id"], DuplicatePair.person_b_id == second["id"]))
    return first, second, pair


def merge(client, pair, keep, other, take=()):
    return client.post(f"/api/duplicates/{pair}/merge", json={
        "survivor_id": keep["id"], "take_from_other": list(take),
        "versions": {keep["id"]: keep["version"], other["id"]: other["version"]}})


def test_seeded_near_duplicates_are_found(db):
    """The seed adds 60 misspelt copies at the end of the 6,000 people."""
    copies = 60
    found = db.scalar(select(func.count(DuplicatePair.person_b_id.distinct())).where(
        DuplicatePair.person_b_id.between(6000 - copies + 1, 6000)))
    assert found >= copies * 0.95
    total = db.scalar(select(func.count()).select_from(DuplicatePair).where(DuplicatePair.person_b_id <= 6000))
    assert total <= copies * 1.3, "too many false alarms"


def test_creating_a_likely_duplicate_asks_first(org, person_payload, twin_records):
    first, *_ = twin_records
    again = person_payload(org, full_name="Lakshmy Example", phone=first["phone"],
                           date_of_birth=first["date_of_birth"])
    refused = org.post("/api/persons", json=again)
    assert refused.status_code == 409
    detail = refused.json()["detail"]
    assert detail["code"] == "possible_duplicates" and first["id"] in {m["id"] for m in detail["matches"]}
    assert org.post("/api/persons", json=again | {"confirm_not_duplicate": True}).status_code == 201


def test_brothers_with_a_family_phone_are_not_duplicates(org, person_payload):
    phone = next(phones)
    for name, birth in (("Arun Selvaraj", "2005-01-01"), ("Karthik Selvaraj", "2008-02-02")):
        answer = org.post("/api/persons", json=person_payload(org, full_name=name, phone=phone, date_of_birth=birth))
        assert answer.status_code == 201, answer.text


def test_a_match_in_another_organisation_is_not_revealed(org, super_, person_payload, db):
    other = db.scalar(select(Person).where(
        Person.organization_id != org.me["organization_id"], Person.phone.is_not(None),
        Person.deleted_at.is_(None)).limit(1))
    copy = person_payload(org, full_name=other.full_name, phone=other.phone,
                          date_of_birth=other.date_of_birth.isoformat())
    created = org.post("/api/persons", json=copy)
    assert created.status_code == 201
    pair = db.scalar(select(DuplicatePair.id).where(
        DuplicatePair.person_a_id == other.id, DuplicatePair.person_b_id == created.json()["id"]))
    assert org.get(f"/api/duplicates/{pair}").status_code == 404
    assert super_.get(f"/api/duplicates/{pair}").status_code == 200


def test_merge_keeps_every_activity_and_records_it(org, twin_records, db):
    first, second, pair = twin_records
    before = db.scalar(select(func.count()).select_from(Activity))
    result = merge(org, pair, first, second, take=["city", "attributes.section"])
    assert result.json() == {"survivor_id": first["id"], "activities_moved": 1, "activities_already_present": 1}
    merged = org.get(f"/api/persons/{first['id']}").json()
    assert {a["title"] for a in merged["activities"]} == {"Shared Event", "Only first", "Only second"}
    assert merged["person"]["city"] == "Erode" and merged["person"]["full_name"] == "Lakshmi Example"
    assert merged["person"]["attributes"] == {"cgpa": 8, "section": "B"}
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(Activity)) == before, "no activity row may be lost"
    gone = db.get(Person, second["id"])
    assert gone.deleted_at is not None and gone.merged_into_id == first["id"]
    log = db.scalar(select(AuditLog).where(AuditLog.action == "merge", AuditLog.entity_id == first["id"]))
    assert log.details["merged_code"] == second["person_code"]
    assert log.details["merged_record"]["full_name"] == "Laxmi Example"
    only_second = next(a["id"] for a in merged["activities"] if a["title"] == "Only second")
    assert log.details["moved_activity_ids"] == [only_second], "a merge can be reversed by hand"


def test_the_merged_record_is_gone_from_lists_and_points_to_the_kept_one(org, twin_records, search):
    first, second, pair = twin_records
    merge(org, pair, first, second)
    assert search(org, q=second["person_code"])["total"] == 0
    answer = org.get(f"/api/persons/{second['id']}")
    assert answer.status_code == 404 and answer.json()["detail"]["into"] == first["id"]
    assert merge(org, pair, first, second).status_code == 404, "a pair can be merged only once"


def test_merge_stops_if_a_record_changed_meanwhile(org, twin_records):
    first, second, pair = twin_records
    assert merge(org, pair, first | {"version": 99}, second).status_code == 409


def test_dismissed_pairs_do_not_come_back(org, super_, twin_records, db):
    *_, pair = twin_records
    assert org.post(f"/api/duplicates/{pair}/dismiss").status_code == 204
    assert super_.post("/api/duplicates/scan").status_code == 200
    db.expire_all()
    assert db.get(DuplicatePair, pair).status == "dismissed"


def test_only_admins_review_duplicates(dept, viewer):
    for client in (dept, viewer):
        assert client.get("/api/duplicates").status_code == 403


def test_dashboard_matches_the_scope(super_, org, dept, viewer, search):
    for client in (super_, org, dept, viewer):
        data = client.get("/api/dashboard").json()
        total = search(client)["total"]
        assert data["people"] == total
        assert sum(t["count"] for t in data["by_org_type"]) == total
        assert sum(t["count"] for t in data["by_person_type"]) == total
    assert viewer.get("/api/dashboard").json()["pending_duplicates"] is None
