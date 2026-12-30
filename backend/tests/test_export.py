import csv
import io
import json
import time

import openpyxl
import pytest
from sqlalchemy import select

from app.models import ExportLog, Person
from app.services.exporter import PDF_MAX_ROWS, safe_cell


def export(client, fmt, columns=None, **selection):
    selection = selection or {"filter": {}}
    return client.post("/api/exports", json={"format": fmt, "columns": columns, "selection": selection})


def read_csv(response):
    return list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))


def test_csv_has_every_matching_row_and_only_the_scope(org, search):
    rows = read_csv(export(org, "csv", ["person_code", "organization"], filter={"person_types": ["student"]}))
    assert len(rows) == search(org, person_types=["student"])["total"]
    assert {r["Organisation"] for r in rows} == {org.me["organization"]}


def test_selected_ids_outside_the_scope_are_dropped(dept, search, db):
    mine = search(dept)["rows"][0]["id"]
    other = db.scalar(select(Person.id).where(Person.department_id != dept.me["department_id"]).limit(1))
    assert len(read_csv(export(dept, "csv", ids=[mine, other]))) == 1
    assert export(dept, "csv", ids=[other]).status_code == 422


def test_json_and_excel_carry_the_same_rows(org, search):
    chosen = [r["id"] for r in search(org, page_size=20)["rows"]]
    from_json = json.loads(export(org, "json", ids=chosen).content)
    sheet = openpyxl.load_workbook(io.BytesIO(export(org, "xlsx", ids=chosen).content), read_only=True).active
    from_excel = list(sheet.iter_rows(values_only=True))
    assert len(from_json) == 20 and len(from_excel) == 21
    assert [r["person_code"] for r in from_json] == [r[0] for r in from_excel[1:]]


def test_pdf_is_limited(super_, org, search):
    assert search(super_)["total"] > PDF_MAX_ROWS
    refused = export(super_, "pdf")
    assert refused.status_code == 422 and "2,000" in refused.json()["detail"]
    chosen = [r["id"] for r in search(org, page_size=5)["rows"]]
    assert export(org, "pdf", ids=chosen).content.startswith(b"%PDF")


@pytest.mark.parametrize("value", ["=1+1", "+1", "-1", "@SUM(A1)", "\t=1", "  =1"])
def test_formulas_are_neutralised(value):
    assert safe_cell(value) == "'" + value


def test_formula_injection_through_a_real_record(org, person_payload):
    evil = '=HYPERLINK("http://bad.example","Click")'
    person = org.post("/api/persons", json=person_payload(org, full_name=evil)).json()
    row = read_csv(export(org, "csv", ["full_name"], ids=[person["id"]]))[0]
    assert row["Name"] == "'" + evil
    sheet = openpyxl.load_workbook(io.BytesIO(export(org, "xlsx", ["full_name"], ids=[person["id"]]).content)).active
    assert sheet["A2"].data_type == "s" and sheet["A2"].value == "'" + evil


@pytest.mark.parametrize("fmt", ["csv", "json"])
def test_viewer_exports_are_masked(viewer, search, db, fmt):
    row = next(r for r in search(viewer)["rows"] if r["phone"])
    real = db.get(Person, row["id"])
    content = export(viewer, fmt, ids=[row["id"]]).text
    assert real.phone not in content and real.date_of_birth.isoformat() not in content
    assert "********" in content


def test_every_export_is_logged(viewer, org, db):
    export(viewer, "csv", ["full_name"], filter={"q": "priya"})
    time.sleep(0.1)
    log = db.scalar(select(ExportLog).order_by(ExportLog.id.desc()).limit(1))
    assert (log.user_id, log.status, log.masked) == (viewer.me["id"], "completed", True)
    assert log.filters == {"filter": {"q": "priya"}} and log.row_count > 0
    assert org.get("/api/exports").json()["rows"][0]["id"] == log.id


def test_unknown_columns_are_refused(org):
    assert export(org, "csv", ["password_hash"]).status_code == 422
