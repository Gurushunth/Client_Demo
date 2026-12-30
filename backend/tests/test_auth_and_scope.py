"""Who can sign in, and what each role can reach. Every check goes through the API."""

import pytest
from conftest import new_client
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from app.models import Person, User, UserSession


def outside_person(db, me):
    return db.scalar(select(Person).where(Person.organization_id != me["organization_id"]).limit(1))


def test_nothing_is_available_without_signing_in():
    client = new_client()
    assert client.get("/api/meta").status_code == 401
    assert client.post("/api/persons/search", json={}).status_code == 401
    assert client.get("/api/persons/1").status_code == 401


def test_session_cookie_is_http_only_and_password_is_hashed(db):
    client = new_client()
    response = client.post("/api/auth/login", json={
        "email": "SuperAdmin@example.com", "password": "test-super_admin"})
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert db.scalar(select(User.password_hash).limit(1)).startswith("$argon2id$")
    token = client.cookies["portal_session"]
    assert db.scalar(select(func.count()).select_from(UserSession)
                     .where(UserSession.token_hash == token)) == 0, "the raw token must not be stored"


def test_logout_ends_the_session_on_the_server():
    client = new_client()
    client.post("/api/auth/login", json={"email": "viewer@example.com", "password": "test-viewer"})
    token = client.cookies["portal_session"]
    assert client.post("/api/auth/logout").status_code == 204
    client.cookies.set("portal_session", token, path="/api")
    assert client.get("/api/auth/me").status_code == 401


def test_login_is_rate_limited():
    client = new_client()
    wrong = {"email": "someone@example.com", "password": "nope"}
    assert [client.post("/api/auth/login", json=wrong).status_code for _ in range(6)] == [401] * 5 + [429]


def test_changes_need_the_csrf_header(org):
    response = org.post("/api/persons/search", json={}, headers={"X-Requested-With": ""})
    assert response.status_code == 403


def test_super_admin_sees_the_whole_district(super_, search, db):
    assert search(super_)["total"] == db.scalar(
        select(func.count()).select_from(Person).where(Person.deleted_at.is_(None)))


@pytest.mark.parametrize("role", ["org", "viewer"])
def test_organisation_roles_see_only_their_organisation(clients, search, role):
    client = clients[role]
    result = search(client)
    assert result["total"] > 0
    assert {r["organization_id"] for r in result["rows"]} == {client.me["organization_id"]}


def test_department_staff_see_only_their_department(dept, search):
    result = search(dept)
    assert result["total"] > 0
    assert {r["department_id"] for r in result["rows"]} == {dept.me["department_id"]}


@pytest.mark.parametrize("role", ["org", "dept", "viewer"])
def test_asking_for_another_organisation_does_not_widen_the_scope(clients, search, db, role):
    client = clients[role]
    other = outside_person(db, client.me)
    assert search(client, organization_ids=[other.organization_id])["total"] == 0
    assert search(client, q=other.person_code)["total"] == 0
    assert client.get(f"/api/persons/{other.id}").status_code == 404


def test_reference_data_is_scoped_too(org, dept):
    assert len(org.get("/api/meta").json()["organizations"]) == 1
    assert len(dept.get("/api/meta").json()["departments"]) == 1


def test_viewer_cannot_change_anything(viewer, search):
    row = search(viewer)["rows"][0]
    assert viewer.post("/api/persons", json={}).status_code == 403
    assert viewer.put(f"/api/persons/{row['id']}", json={}).status_code == 403
    assert viewer.post(f"/api/persons/{row['id']}/activities", json={}).status_code == 403


def test_viewer_gets_masked_values_and_cannot_probe_phone_numbers(viewer, org, search, db):
    row = next(r for r in search(viewer)["rows"] if r["phone"])
    real = db.get(Person, row["id"])
    assert row["phone"] == "*" * 8 + real.phone[-2:]
    assert row["date_of_birth"] == f"{real.date_of_birth.year}-**-**"
    assert viewer.get(f"/api/persons/{row['id']}").json()["history"] == []
    assert search(viewer, q=real.phone)["total"] == 0
    assert search(org, q=real.phone)["total"] >= 1


def test_people_cannot_be_created_or_moved_outside_the_scope(org, dept, person_payload, search, db):
    other = outside_person(db, org.me)
    payload = person_payload(org, organization_id=other.organization_id, department_id=other.department_id)
    assert org.post("/api/persons", json=payload).status_code == 403
    row = search(dept)["rows"][0]
    elsewhere = next(d["id"] for d in org.get("/api/meta").json()["departments"]
                     if d["id"] != dept.me["department_id"])
    moved = {k: row[k] for k in person_payload(org)} | {"department_id": elsewhere, "version": row["version"]}
    assert dept.put(f"/api/persons/{row['id']}", json=moved).status_code == 403


def test_the_audit_log_cannot_be_rewritten(db):
    for statement in ("update audit_log set action = 'x'", "delete from audit_log"):
        with pytest.raises(DBAPIError, match="append-only"):
            db.execute(text(statement))
        db.rollback()
