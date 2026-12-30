"""Exports to CSV, Excel, JSON and PDF.

Rows are read with a server-side cursor in batches, so an export of the whole
district uses about as much memory as an export of a few hundred people.
"""

import csv
import io
import json
import os
import tempfile
from collections.abc import Callable, Iterator
from datetime import datetime
from typing import Any
from xml.sax.saxutils import escape

import xlsxwriter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from ..models import Organization, OrgType, Person, PersonType, User
from ..reference import STATUSES
from ..scope import is_masked
from .people import mask_phone

BATCH = 2000
PDF_MAX_ROWS = 2000
PDF_MAX_COLUMNS = 10

BASE_COLUMNS = {
    "person_code": "Code", "full_name": "Name", "person_type": "Type", "organization": "Organisation",
    "organization_type": "Organisation type", "department": "Department", "email": "E-mail",
    "phone": "Phone", "date_of_birth": "Date of birth", "gender": "Gender", "address": "Address",
    "city": "City", "status": "Status", "joined_on": "Joined", "updated_at": "Updated",
}


def available_columns(db: Session) -> dict[str, str]:
    columns = dict(BASE_COLUMNS)
    for person_type in db.scalars(select(PersonType).order_by(PersonType.sort_order)):
        for field in person_type.fields:
            columns.setdefault(field["key"], field["label"])
    return columns


def safe_cell(value: Any) -> Any:
    """Stop spreadsheets from running a value as a formula.

    A leading = + - @, tab or line break makes Excel treat text as a formula, so
    a person named "=HYPERLINK(...)" could attack whoever opens the file. A
    leading apostrophe turns it back into plain text.
    """
    if isinstance(value, str) and value.lstrip(" ").startswith(("=", "+", "-", "@", "\t", "\r", "\n", "＝", "＋", "－", "＠")):
        return "'" + value
    return value


def read_rows(db: Session, user: User, statement: Select, columns: list[str]) -> Iterator[list[Any]]:
    organisations = {o.id: o for o in db.scalars(select(Organization))}
    org_types = {t.code: t.label for t in db.scalars(select(OrgType))}
    person_types = {t.code: t.label for t in db.scalars(select(PersonType))}
    masked = is_masked(user)

    def birth(p):
        if p.date_of_birth is None:
            return None
        return f"{p.date_of_birth.year}-**-**" if masked else p.date_of_birth.isoformat()

    getters: dict[str, Callable[[Any], Any]] = {
        "person_type": lambda p: person_types.get(p.person_type, p.person_type),
        "organization": lambda p: organisations[p.organization_id].name,
        "organization_type": lambda p: org_types.get(organisations[p.organization_id].type),
        "department": lambda p: organisations[p.department_id].name,
        "phone": lambda p: mask_phone(p.phone) if masked else p.phone,
        "date_of_birth": birth,
        "status": lambda p: STATUSES[p.status],
        "joined_on": lambda p: p.joined_on and p.joined_on.isoformat(),
        "updated_at": lambda p: p.updated_at.strftime("%Y-%m-%d %H:%M"),
    }

    def plain(key: str) -> Callable[[Any], Any]:
        if key in BASE_COLUMNS:
            return lambda p: getattr(p, key)
        return lambda p: p.attributes.get(key)

    read = [getters.get(key) or plain(key) for key in columns]
    rows = db.execute(
        statement.with_only_columns(
            Person.person_code, Person.full_name, Person.email, Person.phone, Person.date_of_birth,
            Person.gender, Person.address, Person.city, Person.organization_id, Person.department_id,
            Person.person_type, Person.status, Person.joined_on, Person.updated_at, Person.attributes,
        ).order_by(Person.full_name, Person.id),
        execution_options={"stream_results": True, "yield_per": BATCH})
    for person in rows:
        yield [get(person) for get in read]


def flat(value: Any) -> Any:
    return ", ".join(map(str, value)) if isinstance(value, list) else value


def csv_chunks(labels: list[str], rows: Iterator[list]) -> Iterator[bytes]:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(labels)
    yield b"\xef\xbb\xbf"  # tells Excel that the file is UTF-8
    for number, row in enumerate(rows, 1):
        writer.writerow([safe_cell(flat(v)) for v in row])
        if number % 500 == 0:
            yield buffer.getvalue().encode()
            buffer.seek(0)
            buffer.truncate()
    yield buffer.getvalue().encode()


def json_chunks(keys: list[str], rows: Iterator[list]) -> Iterator[bytes]:
    yield b"["
    batch: list[str] = []
    first = True
    for row in rows:
        batch.append(json.dumps(dict(zip(keys, row, strict=True)), ensure_ascii=False))
        if len(batch) == 500:
            yield (("" if first else ",\n") + ",\n".join(batch)).encode()
            batch, first = [], False
    if batch:
        yield (("" if first else ",\n") + ",\n".join(batch)).encode()
    yield b"]\n"


def file_chunks(write: Callable[[str], None], suffix: str) -> Iterator[bytes]:
    """Excel and PDF need a finished file, so build it on disk and stream that."""
    handle, path = tempfile.mkstemp(suffix=suffix)
    os.close(handle)
    try:
        write(path)
        with open(path, "rb") as file:
            while chunk := file.read(256 * 1024):
                yield chunk
    finally:
        os.unlink(path)


def xlsx_chunks(labels: list[str], rows: Iterator[list]) -> Iterator[bytes]:
    def write(path: str) -> None:
        # Text is written as text: nothing is guessed to be a formula, link or number.
        with xlsxwriter.Workbook(path, {"constant_memory": True}) as book:
            sheet = book.add_worksheet("People")
            bold = book.add_format({"bold": True, "bg_color": "#E2EFE9"})
            sheet.set_column(0, len(labels) - 1, 20)
            sheet.freeze_panes(1, 0)
            for column, label in enumerate(labels):
                sheet.write_string(0, column, label, bold)
            last = 0
            for last, row in enumerate(rows, 1):
                for column, value in enumerate(row):
                    value = safe_cell(flat(value))
                    if isinstance(value, int | float):
                        sheet.write_number(last, column, value)
                    elif value is not None:
                        sheet.write_string(last, column, str(value))
            sheet.autofilter(0, 0, max(last, 1), len(labels) - 1)

    return file_chunks(write, ".xlsx")


def pdf_chunks(labels: list[str], rows: Iterator[list], printed_for: str) -> Iterator[bytes]:
    body = ParagraphStyle("cell", fontName="Helvetica", fontSize=6.5, leading=8, wordWrap="CJK")
    head = ParagraphStyle("head", parent=body, fontName="Helvetica-Bold", textColor=colors.white)
    title = ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=13, leading=17)

    def write(path: str) -> None:
        page = landscape(A4)
        document = SimpleDocTemplate(
            path, pagesize=page, leftMargin=10 * mm, rightMargin=10 * mm, topMargin=10 * mm,
            bottomMargin=12 * mm, title="People export", author="People Data Portal")
        width = (page[0] - 20 * mm) / len(labels)
        header = [Paragraph(escape(label), head) for label in labels]
        cells = [[Paragraph(escape(str(flat(v)) if v is not None else ""), body) for v in row] for row in rows]
        table = Table([header, *cells], colWidths=[width] * len(labels), repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f5e4d")),
            ("LINEBELOW", (0, 1), (-1, -1), 0.25, colors.HexColor("#d7dfda")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
        ]))

        def footer(canvas, doc):
            canvas.setFont("Helvetica", 7)
            canvas.drawString(10 * mm, 6 * mm, f"Exported by {printed_for} on {datetime.now():%d %b %Y %H:%M}")
            canvas.drawRightString(page[0] - 10 * mm, 6 * mm, f"Page {doc.page}")

        document.build([Paragraph(f"People ({len(cells):,} records)", title), Spacer(1, 3 * mm), table],
                       onFirstPage=footer, onLaterPages=footer)

    return file_chunks(write, ".pdf")
