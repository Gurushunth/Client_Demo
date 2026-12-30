import io

import openpyxl
import pytest
from sqlalchemy import func, select

from app.models import Person


def upload(client, text, name="people.csv", **form):
    content = text.encode() if isinstance(text, str) else text
    return client.post("/api/imports", files={"file": (name, content)}, data=form)


HEADER = "full_name,email,phone,date_of_birth,city,department,person_type,cgpa,employee_id\n"
FILE = HEADER + (
    "Import One,one@example.com,5558800001,1949-01-01,Salem,CSE,student,8.1,\n"
    "Import Two,not-an-email,12,1949-01-02,Salem,CSE,student,,\n"
    ",x@example.com,5558800003,2999-01-01,Salem,NOPE,wizard,,\n"
    "Import Four,,5558800004,1949-01-04,Salem,CSE,student,,E1\n"
    "Import One,one@example.com,5558800001,1949-01-01,Salem,CSE,student,8.1,\n"
    "Import Six,,5558800006,1949-01-06,Erode,Computer Science and Engineering,Student,,\n")


def test_check_reports_each_problem_and_saves_nothing(org, db):
    before = db.scalar(select(func.count()).select_from(Person))
    report = upload(org, FILE).json()
    assert (report["total"], report["valid"], report["rejected"]) == (6, 2, 4)
    problems = {(p["row"], p["column"]) for p in report["problems"]}
    assert {(3, "E-mail"), (3, "Phone"), (4, "Name"), (4, "Date of birth"), (4, "Department"), (4, "Type"),
            (5, "Employee ID"), (6, "row")} <= problems
    assert db.scalar(select(func.count()).select_from(Person)) == before


def test_commit_adds_the_good_rows_once(org, search):
    result = upload(org, FILE, commit="true").json()
    assert result["committed"] and result["valid"] == 2
    row = search(org, q="5558800001")["rows"][0]
    assert row["attributes"] == {"cgpa": 8.1} and row["organization_id"] == org.me["organization_id"]
    assert org.get(f"/api/persons/{row['id']}").json()["history"][0]["action"] == "import"
    again = upload(org, FILE, commit="true")
    assert again.status_code == 422, "the same file must not add people twice"


def test_two_spellings_in_one_file_are_questioned(org):
    text = HEADER + ("Spelling Kaviya,,5558800021,1949-02-01,Salem,CSE,student,,\n"
                     "Spelling Kavya,,5558800021,1949-02-01,Salem,CSE,student,,\n"
                     "Spelling Brother,,5558800021,1951-02-01,Salem,CSE,student,,\n")
    report = upload(org, text).json()
    assert [(p["row"], "row 2" in p["problem"]) for p in report["problems"]] == [(3, True)]
    assert upload(org, text, include_possible="true").json()["valid"] == 3


def test_excel_and_our_own_export_can_be_imported(org, search):
    ids = [r["id"] for r in search(org, person_types=["student"], page_size=3)["rows"]]
    exported = org.post("/api/exports", json={"format": "xlsx", "selection": {"ids": ids}}).content
    book = openpyxl.load_workbook(io.BytesIO(exported))
    for n in range(2, 5):
        book.active[f"B{n}"], book.active[f"H{n}"], book.active[f"I{n}"] = f"Brand New {n}", f"555770000{n}", f"1948-01-0{n}"
    changed = io.BytesIO()
    book.save(changed)
    report = upload(org, changed.getvalue(), "export.xlsx").json()
    assert report["valid"] == 3, report["problems"]


@pytest.mark.parametrize("name, content", [
    ("a.txt", "x"), ("a.xlsx", "not a zip"), ("a.csv", ""), ("a.csv", HEADER), ("a.csv", "full_name,shoe_size\nA,1\n")])
def test_unusable_files_get_a_clear_answer(org, name, content):
    answer = upload(org, content, name)
    assert answer.status_code == 422 and isinstance(answer.json()["detail"], str)


def test_import_respects_the_scope_and_role(org, dept, viewer, super_):
    other = next(o for o in super_.get("/api/meta").json()["organizations"] if o["id"] != org.me["organization_id"])
    text = f"full_name,city,organization,department,person_type\nSomeone New,Salem,{other['code']},CSE,student\n"
    assert upload(org, text).json()["valid"] == 0
    assert upload(dept, text).status_code == 403 and upload(viewer, text).status_code == 403


def test_audit_log_is_scoped(org, super_, dept):
    assert dept.get("/api/audit").status_code == 403
    mine = org.get("/api/audit").json()
    assert mine["total"] > 0 and {r["organization"] for r in mine["rows"]} == {org.me["organization"]}
    assert super_.get("/api/audit").json()["total"] >= mine["total"]
    assert {r["action"] for r in org.get("/api/audit?action=import").json()["rows"]} <= {"import"}
