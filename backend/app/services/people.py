"""Turning filters into SQL, and people into JSON."""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from fastapi import HTTPException
from sqlalchemy import Select, and_, exists, func, literal, or_, select, text
from sqlalchemy.orm import Session, aliased, joinedload

from ..models import Activity, Organization, Person, PersonType, User
from ..schemas import PersonFilter, Selection
from ..scope import is_masked, visible_persons

# How similar a word must be to count as a likely misspelling (0-1).
FUZZY_THRESHOLD = 0.5
MIN_FUZZY_LENGTH = 4
MAX_WORDS = 8

Org = aliased(Organization)
Dept = aliased(Organization)

SORTS = {
    "full_name": Person.full_name, "person_code": Person.person_code, "city": Person.city,
    "person_type": Person.person_type, "status": Person.status, "joined_on": Person.joined_on,
    "updated_at": Person.updated_at, "organization": Org.name, "department": Dept.name,
}


@dataclass
class PersonQuery:
    statement: Select[tuple[Person]]
    keyword: str = ""
    fuzzy_words: list[str] = field(default_factory=list)


def _like(value: str) -> str:
    return "%" + value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _contains(word: str, user: User):
    condition = Person.search_text.like(_like(word))
    # Phone numbers can be searched only by people who may see them.
    if word.isdigit() and len(word) >= 4 and not is_masked(user):
        condition = or_(condition, Person.phone.like(_like(word)))
    return condition


def build_query(db: Session, user: User, f: PersonFilter) -> PersonQuery:
    query = visible_persons(user)

    if f.organization_ids:
        query = query.where(Person.organization_id.in_(f.organization_ids))
    if f.org_types:
        query = query.where(Person.organization_id.in_(
            select(Organization.id).where(Organization.type.in_(f.org_types))))
    if f.department_codes:
        query = query.where(Person.department_id.in_(
            select(Organization.id).where(
                Organization.kind == "department", Organization.code.in_(f.department_codes))))
    if f.person_types:
        query = query.where(Person.person_type.in_(f.person_types))
    if f.class_years:
        query = query.where(Person.attributes["class_year"].astext.in_(f.class_years))
    if f.cities:
        query = query.where(Person.city.in_(f.cities))
    if f.statuses:
        query = query.where(Person.status.in_(f.statuses))
    if f.min_cgpa is not None:
        query = query.where(Person.attributes["cgpa"].as_float() >= f.min_cgpa)
    if f.joined_from:
        query = query.where(Person.joined_on >= f.joined_from)
    if f.joined_to:
        query = query.where(Person.joined_on <= f.joined_to)
    if f.updated_from:
        query = query.where(Person.updated_at >= f.updated_from)
    if f.updated_to:
        query = query.where(Person.updated_at < f.updated_to + timedelta(days=1))
    if f.activity_kinds or f.activity_from or f.activity_to:
        event = [Activity.person_id == Person.id]
        if f.activity_kinds:
            event.append(Activity.kind.in_(f.activity_kinds))
        if f.activity_from:
            event.append(Activity.event_date >= f.activity_from)
        if f.activity_to:
            event.append(Activity.event_date <= f.activity_to)
        query = query.where(exists().where(and_(*event)))

    result = PersonQuery(query)
    words = f.q.lower().split()[:MAX_WORDS]
    if not words:
        return result
    result.keyword = " ".join(words)
    db.execute(text(f"set local pg_trgm.word_similarity_threshold = {FUZZY_THRESHOLD}"))
    for word in words:
        exact = _contains(word, user)
        # Codes and numbers have to match exactly: a similar code is a different person.
        fuzzy = f.fuzzy != "off" and len(word) >= MIN_FUZZY_LENGTH and not any(c.isdigit() for c in word)
        if fuzzy and f.fuzzy == "auto":
            # Fall back to similar spellings only when the word itself is nowhere to be found.
            fuzzy = not db.scalar(select(visible_persons(user).where(exact).exists()))
        if fuzzy:
            result.fuzzy_words.append(word)
            exact = or_(exact, literal(word).op("<%")(Person.search_text))
        result.statement = result.statement.where(exact)
    return result


def order(query: PersonQuery, sort: str | None, descending: bool) -> Select[tuple[Person]]:
    statement = query.statement
    if sort is None:
        if query.keyword:
            closeness = func.word_similarity(query.keyword, func.lower(Person.full_name))
            return statement.order_by(closeness.desc(), Person.full_name, Person.id)
        return statement.order_by(Person.full_name, Person.id)
    if sort not in SORTS:
        raise HTTPException(422, f"Cannot sort by {sort}")
    if sort == "organization":
        statement = statement.join(Org, Org.id == Person.organization_id)
    if sort == "department":
        statement = statement.join(Dept, Dept.id == Person.department_id)
    column = SORTS[sort].desc() if descending else SORTS[sort].asc()
    if sort == "joined_on":  # the only sortable column that can be empty
        column = column.nulls_last()
    return statement.order_by(column, Person.id.desc() if descending else Person.id)


def selected_persons(db: Session, user: User, selection: Selection) -> Select[tuple[Person]]:
    """The same scoping applies to hand-picked ids: ids outside it are dropped."""
    if selection.ids is not None:
        return visible_persons(user).where(Person.id.in_(selection.ids))
    return build_query(db, user, selection.filter).statement


def with_organisations(statement: Select[tuple[Person]]) -> Select[tuple[Person]]:
    return statement.options(joinedload(Person.organization), joinedload(Person.department))


def mask_phone(phone: str | None) -> str | None:
    return phone and "*" * max(0, len(phone) - 2) + phone[-2:]


def person_out(person: Person, user: User) -> dict[str, Any]:
    masked = is_masked(user)
    dob = person.date_of_birth
    return {
        "id": person.id, "person_code": person.person_code, "full_name": person.full_name,
        "email": person.email,
        "phone": mask_phone(person.phone) if masked else person.phone,
        "date_of_birth": dob and (f"{dob.year}-**-**" if masked else dob.isoformat()),
        "gender": person.gender, "address": person.address, "city": person.city,
        "organization_id": person.organization_id, "organization": person.organization.name,
        "org_type": person.organization.type,
        "department_id": person.department_id, "department": person.department.name,
        "department_code": person.department.code,
        "person_type": person.person_type, "status": person.status,
        "joined_on": person.joined_on, "attributes": person.attributes,
        "version": person.version, "created_at": person.created_at, "updated_at": person.updated_at,
    }


def clean_attributes(person_type: PersonType, values: dict[str, Any]) -> dict[str, Any]:
    """Keep the JSONB column tidy: only known fields, each with the right type."""
    known = {f["key"]: f for f in person_type.fields}
    unknown = set(values) - set(known)
    if unknown:
        raise HTTPException(422, f"Unknown fields for {person_type.label}: {', '.join(sorted(unknown))}")
    clean: dict[str, Any] = {}
    for key, value in values.items():
        if value is None or value == "" or value == []:
            continue
        spec = known[key]
        if spec["type"] == "number":
            try:
                number = float(value)
            except (TypeError, ValueError):
                raise HTTPException(422, f"{spec['label']} must be a number") from None
            if not 0 <= number <= 1000:
                raise HTTPException(422, f"{spec['label']} is out of range")
            clean[key] = int(number) if number.is_integer() and key != "cgpa" else number
        elif spec["type"] == "list":
            items = value.split(",") if isinstance(value, str) else value
            if not isinstance(items, Iterable):
                raise HTTPException(422, f"{spec['label']} must be a list")
            clean[key] = [s for s in (str(i).strip()[:60] for i in items) if s][:30]
        else:
            clean[key] = str(value).strip()[:200]
    if clean.get("cgpa", 0) > 10:
        raise HTTPException(422, "CGPA must be between 0 and 10")
    return clean


def validate_placement(db: Session, user: User, data) -> PersonType:
    """The organisation, department and type must fit together and be in the user's scope."""
    org = db.get(Organization, data.organization_id)
    dept = db.get(Organization, data.department_id)
    in_scope = user.role == "super_admin" or (
        user.organization_id == data.organization_id
        and user.department_id in (None, data.department_id))
    if not in_scope:
        raise HTTPException(403, "You can only add or move people within your own organisation or department")
    if not org or org.kind != "organisation" or not dept or dept.parent_id != org.id:
        raise HTTPException(422, "The department does not belong to the organisation")
    person_type = db.get(PersonType, data.person_type)
    if person_type is None:
        raise HTTPException(422, "Unknown person type")
    return person_type
