"""Tests run against a real PostgreSQL, in a separate database that is recreated each run."""

import os

TEST_DB = "people_portal_test"
ADMIN_DB = os.environ.get("POSTGRES_DB", "people_portal")
os.environ["POSTGRES_DB"] = TEST_DB
for role in ("SUPER_ADMIN", "ORG_ADMIN", "DEPT_STAFF", "VIEWER"):
    os.environ[f"DEMO_{role}_PASSWORD"] = f"test-{role.lower()}"

import psycopg  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import seed  # noqa: E402
from app.bootstrap import migrate  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.db import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402

ACCOUNTS = {
    "super": ("superadmin@example.com", "test-super_admin"),
    "org": ("orgadmin@example.com", "test-org_admin"),
    "dept": ("deptstaff@example.com", "test-dept_staff"),
    "viewer": ("viewer@example.com", "test-viewer"),
}


@pytest.fixture(scope="session", autouse=True)
def database():
    s = get_settings()
    with psycopg.connect(host=s.postgres_host, port=s.postgres_port, user=s.postgres_user,
                         password=s.postgres_password, dbname=ADMIN_DB, autocommit=True) as admin:
        admin.execute(f"drop database if exists {TEST_DB} with (force)")
        admin.execute(f"create database {TEST_DB}")
    migrate()
    with seed.connect() as conn:
        seed.seed(conn, total=6000, random_seed=7)
    yield
    engine.dispose()


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


def new_client() -> TestClient:
    return TestClient(app, headers={"X-Requested-With": "portal"})


@pytest.fixture(scope="session")
def clients(database):
    signed_in = {}
    for name, (email, password) in ACCOUNTS.items():
        client = new_client()
        response = client.post("/api/auth/login", json={"email": email, "password": password})
        assert response.status_code == 200, response.text
        client.me = response.json()
        signed_in[name] = client
    return signed_in


@pytest.fixture
def super_(clients):
    return clients["super"]


@pytest.fixture
def org(clients):
    return clients["org"]


@pytest.fixture
def dept(clients):
    return clients["dept"]


@pytest.fixture
def viewer(clients):
    return clients["viewer"]


@pytest.fixture
def search():
    def run(client, page_size=100, **filters):
        response = client.post("/api/persons/search", json={"filter": filters, "page_size": page_size})
        assert response.status_code == 200, response.text
        return response.json()

    return run


@pytest.fixture
def person_payload():
    """A valid new person in the organisation admin's own college."""
    def make(client, **changes):
        me = client.me
        meta = client.get("/api/meta").json()
        department = next(d for d in meta["departments"]
                          if d["organization_id"] == me["organization_id"] and d["code"] == "CSE")
        return {
            "full_name": "Test Person", "email": None, "phone": None, "date_of_birth": None,
            "city": "Coimbatore", "organization_id": me["organization_id"],
            "department_id": department["id"], "person_type": "student", "status": "active",
            "attributes": {},
        } | changes

    return make
