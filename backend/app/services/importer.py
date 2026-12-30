"""Reading people from a CSV or Excel file.

Every row is checked with the same rules as the "Add person" form. The result
lists each problem with its row number, so the file can be corrected.
"""

import csv
import io
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

import openpyxl
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import insert, select, text
from sqlalchemy.orm import Session

from ..models import AuditLog, Organization, Person, PersonType, User
from ..reference import STATUSES
from ..schemas import PersonIn
from ..scope import organization_scope
from . import audit, duplicates
from .exporter import BASE_COLUMNS, available_columns
from .people import clean_attributes, validate_placement

MAX_ROWS = 5000
MAX_BYTES = 10 * 1024 * 1024
REQUIRED = ("full_name", "city", "department", "person_type")
TEMPLATE = ["full_name", "email", "phone", "date_of_birth", "gender", "address", "city", "organization",
            "department", "person_type", "status", "joined_on", "roll_number", "class_year", "programme",
            "cgpa", "skills", "employee_id", "designation", "experience_years"]


@dataclass
class Report:
    total: int = 0
    people: list[dict[str, Any]] = field(default_factory=list)
    problems: list[dict[str, Any]] = field(default_factory=list)
    possible_duplicates: int = 0

    def add(self, row: int, column: str, problem: str) -> None:
        self.problems.append({"row": row, "column": column, "problem": problem})


def read_table(name: str, content: bytes) -> Iterator[list[Any]]:
    if name.lower().endswith(".xlsx"):
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                # A tiny file can unpack to gigabytes. Refuse before opening it.
                if sum(entry.file_size for entry in archive.infolist()) > 20 * MAX_BYTES:
                    raise HTTPException(422, "This workbook is too large")
            book = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        except HTTPException:
            raise
        except Exception as error:
            raise HTTPException(422, "This is not a readable Excel file (.xlsx)") from error
        for row in book.worksheets[0].iter_rows(values_only=True):
            yield list(row)
    elif name.lower().endswith(".csv"):
        try:
            decoded = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            decoded = content.decode("cp1252", errors="replace")
        try:
            yield from csv.reader(io.StringIO(decoded, newline=""))
        except csv.Error as error:
            raise HTTPException(422, f"This CSV file cannot be read: {error}") from error
    else:
        raise HTTPException(422, "Choose a .csv or .xlsx file")


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime | date):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    cleaned = str(value).strip()
    # Our own exports put an apostrophe before =, +, - and @.
    return cleaned[1:] if cleaned[:1] == "'" and cleaned[1:2] in tuple("=+-@") else cleaned


def _headers(row: list[Any], known: dict[str, str]) -> list[str | None]:
    """Accept both the field name (full_name) and the label used in exports (Name).

    Code, Updated and Organisation type occur in our exports. They are accepted and ignored.
    """
    names = {k: k for k in known} | {label.lower(): k for k, label in reversed(known.items())}
    result: list[str | None] = []
    for value in row:
        wanted = _cell(value).lower()
        key = names.get(wanted) or names.get(wanted.replace(" ", "_"))
        if wanted and key is None:
            raise HTTPException(422, f"Unknown column: {_cell(value)[:60]}. Use the template to see the names.")
        if key in result and key is not None:
            raise HTTPException(422, f"The column {_cell(value)[:60]} appears twice")
        result.append(key)
    missing = [known[k] for k in REQUIRED if k not in result]
    if missing:
        raise HTTPException(422, f"Missing columns: {', '.join(missing)}")
    return result


def check_file(db: Session, user: User, name: str, content: bytes, include_possible: bool) -> Report:
    known = available_columns(db)
    rows = read_table(name, content)
    first = next(rows, None)
    if first is None:
        raise HTTPException(422, "The file is empty")
    headers = _headers(first, known)

    places = db.scalars(select(Organization).where(organization_scope(user))).all()
    organisations = {n.lower(): o for o in places if o.kind == "organisation" for n in (o.code, o.name)}
    departments = {(d.parent_id, n.lower()): d for d in places if d.kind == "department" for n in (d.code, d.name)}
    own = next((o for o in places if o.id == user.organization_id), None)
    types = {n.lower(): t for t in db.scalars(select(PersonType)) for n in (t.code, t.label, t.plural)}
    statuses = {n.lower(): c for c, label in STATUSES.items() for n in (c, label)}

    report = Report()
    seen: dict[tuple, int] = {}
    contacts: dict[tuple, int] = {}
    for number, raw in enumerate(rows, 2):
        cells = {k: _cell(v) for k, v in zip(headers, raw, strict=False) if k}
        if not any(cells.values()):
            continue
        report.total += 1
        if report.total > MAX_ROWS:
            raise HTTPException(422, f"One file can hold up to {MAX_ROWS:,} people. Split it and import the parts.")

        problems: list[tuple[str, str]] = []
        org_text = cells.get("organization", "")
        org = organisations.get(org_text.lower()) if org_text else own
        if org is None:
            problems.append(("organization", f"“{org_text[:60]}” is not an organisation you can add people to"
                             if org_text else "is required"))
        dept_text = cells.get("department", "")
        dept = departments.get((org.id, dept_text.lower())) if org else None
        if org and dept is None:
            problems.append(("department", f"“{dept_text[:60]}” is not a department of {org.name}"))
        person_type = types.get(cells.get("person_type", "").lower())
        if person_type is None:
            problems.append(("person_type", f"“{cells.get('person_type', '')[:60]}” is not a known type"))

        status = cells.get("status", "")
        values = {k: cells.get(k) or None for k in
                  ("full_name", "email", "phone", "date_of_birth", "gender", "address", "city", "joined_on")}
        values["full_name"], values["city"] = values["full_name"] or "", values["city"] or ""
        values["gender"] = values["gender"] and values["gender"].capitalize()
        data = None
        try:
            data = PersonIn(**values, status=statuses.get(status.lower(), status) if status else "active",
                            organization_id=org.id if org else 0, department_id=dept.id if dept else 0,
                            person_type=person_type.code if person_type else "")
        except ValidationError as error:
            problems += [(str(e["loc"][0]), e["msg"].removeprefix("Value error, ").removeprefix("value ")) for e in error.errors()]
        attributes: dict[str, Any] = {}
        if person_type:
            own_fields = {f["key"] for f in person_type.fields}
            extra = {k: v for k, v in cells.items() if v and k not in BASE_COLUMNS}
            for key in set(extra) - own_fields:
                problems.append((key, f"does not apply to {person_type.label.lower()}"))
            try:
                attributes = clean_attributes(person_type, {k: v for k, v in extra.items() if k in own_fields})
                if data and org and dept:
                    validate_placement(db, user, data)
            except HTTPException as error:
                problems.append(("details", str(error.detail)))

        if data and not problems:
            key = (data.full_name.lower(), data.phone, data.date_of_birth, (data.email or "").lower())
            if key in seen:
                problems.append(("row", f"is the same person as row {seen[key]}"))
            else:
                seen[key] = number
                person = data.model_dump() | {"attributes": attributes}
                contact = (data.phone, data.date_of_birth)
                earlier = contacts.setdefault(contact, number) if all(contact) else number
                matches = duplicates.matches_in_scope(db, user, person)
                if matches or earlier != number:
                    report.possible_duplicates += 1
                    if not include_possible:
                        problems.append(("row", f"may already exist as {matches[0][0].full_name} "
                                                f"({matches[0][0].person_code})" if matches else
                                         f"may be the same person as row {earlier} (same phone and birth date)"))
                if not problems:
                    person["_org_code"] = org.code
                    report.people.append(person)
        for column, problem in problems:
            report.add(number, known.get(column, column), problem)
    if report.total == 0:
        raise HTTPException(422, "The file has a header but no people")
    return report


def save(db: Session, user: User, name: str, report: Report) -> None:
    people = report.people
    numbers = db.scalars(text("select nextval('person_code_seq') from generate_series(1, :n)"), {"n": len(people)}).all()
    values = [
        {k: v for k, v in p.items() if k != "_org_code"} | {"person_code": f"{p['_org_code']}-{n:06d}", "version": 1}
        for p, n in zip(people, numbers, strict=True)]
    saved = db.scalars(insert(Person).returning(Person), values).all()
    db.execute(insert(AuditLog), [
        {"user_id": user.id, "organization_id": p.organization_id, "action": "import", "entity_type": "person",
         "entity_id": p.id, "details": {"name": p.full_name, "code": p.person_code, "file": name[:120]}}
        for p in saved])
    for person in saved:
        duplicates.refresh_person(db, person)
    audit.record(db, user, "import_file", "import", file=name[:120], rows=report.total, added=len(saved),
                 rejected=report.total - len(saved))
