"""Turn "CSE students Coimbatore hackathon" into filters, with plain rules.

No AI service is involved: the vocabulary is the user's own departments,
organisations and cities plus a short list of everyday words. Whatever is not
recognised stays a keyword, so nothing the user typed is silently dropped.
"""

import re
from collections.abc import Iterable
from datetime import date, timedelta
from difflib import get_close_matches

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Organization, OrgType, Person, User
from ..reference import ACTIVITY_KINDS, STATUSES
from ..schemas import PersonFilter
from ..scope import organization_scope, person_scope

FILLER = set("""a all and any are at attended by department dept did done find for from get give has have having
in is list me of people person persons please records search show that the their to was were went whose who with
completed participated""".split())

PERSON_WORDS = {
    "student": ("student", "students", "pupil", "pupils"),
    "faculty": ("faculty", "teacher", "teachers", "professor", "professors", "lecturer", "lecturers"),
    "employee": ("employee", "employees"),
    "driver": ("driver", "drivers"),
    "staff": ("staff", "support staff"),
}
ORG_WORDS = {
    "school": ("school", "schools"), "college": ("college", "colleges"),
    "university": ("university", "universities"),
    "it_company": ("it company", "it companies", "it firm", "it firms", "software company", "software companies"),
    "industry": ("industry", "industries", "factory", "factories"),
    "logistics": ("logistics", "logistics firm", "logistics firms", "logistics company", "logistics companies"),
}
ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "final": 4}
YEAR_NAMES = {1: "1st Year", 2: "2nd Year", 3: "3rd Year", 4: "4th Year"}

Term = tuple[str, str | int, str]  # filter field, value, label


def vocabulary(db: Session, user: User) -> dict[str, Term]:
    terms: dict[str, Term] = {}
    for code, forms in ORG_WORDS.items():
        for form in forms:
            terms[form] = ("org_types", code, f"Organisation type: {code.replace('_', ' ')}")
    for org_type in db.scalars(select(OrgType)):
        terms.setdefault(org_type.label.lower(),
                         ("org_types", org_type.code, f"Organisation type: {org_type.label}"))
    for code, forms in PERSON_WORDS.items():
        for form in forms:
            terms[form] = ("person_types", code, f"Person type: {code}")
    for code, label in ACTIVITY_KINDS.items():
        for form in (code, f"{code}s"):
            terms[form] = ("activity_kinds", code, f"Activity: {label}")
    for code, label in STATUSES.items():
        terms[label.lower()] = ("statuses", code, f"Status: {label}")
    for org in db.scalars(select(Organization).where(organization_scope(user))):
        name = org.name.lower()
        if org.kind == "department":
            for form in (org.code.lower(), name):
                terms[form] = ("department_codes", org.code, f"Department: {org.code}")
        elif org.kind == "organisation":
            term: Term = ("organization_ids", org.id, f"Organisation: {org.name}")
            terms[name] = term
            short = re.sub(r" (college) of engineering$", r" \1", name)
            terms[short] = term
    cities = db.scalars(select(Person.city).where(person_scope(user), Person.deleted_at.is_(None)).distinct())
    for city in cities:
        terms[city.lower()] = ("cities", city, f"City: {city}")
    return terms


def parse(text: str, terms: dict[str, Term], today: date) -> dict:
    found: dict[str, list] = {}
    single: dict[str, object] = {}
    understood: list[dict[str, str]] = []
    rest = f" {text} "

    def add(term: Term, words: str) -> None:
        field, value, label = term
        values = found.setdefault(field, [])
        if value not in values:
            values.append(value)
        understood.append({"text": words, "meaning": label})

    def take(pattern: str) -> re.Match | None:
        nonlocal rest
        match = re.search(pattern, rest, re.IGNORECASE)
        if match:
            rest = f"{rest[:match.start()]} {rest[match.end():]}"
        return match

    # Class and year, before single numbers are looked at.
    while m := take(r"\bclass\s*(\d{1,2})\b") or take(r"\b(\d{1,2})(?:st|nd|rd|th)\s+(?:std|standard|grade|class)\b"):
        add(("class_years", f"Class {int(m[1])}", f"Class: {int(m[1])}"), m[0].strip())
    while m := take(r"\b(?:([1-4])(?:st|nd|rd|th)|(first|second|third|fourth|final))[\s-]+years?\b"):
        name = YEAR_NAMES[int(m[1]) if m[1] else ORDINALS[m[2].lower()]]
        add(("class_years", name, f"Year: {name}"), m[0].strip())
    if m := take(r"\bcgpa\s*(?:above|over|of|from|min|minimum|at least|>=|>)?\s*(\d{1,2}(?:\.\d+)?)\+?"):
        if float(m[1]) <= 10:
            single["min_cgpa"] = float(m[1])
            understood.append({"text": m[0].strip(), "meaning": f"CGPA: {m[1]} or more"})

    # Dates. They belong to the event unless the text says joined or updated.
    about = "joined" if take(r"\bjoined\b") else "updated" if take(r"\b(?:updated|changed)\b") else None
    start = end = None
    if m := take(r"\b(?:in the )?last (\d{1,3}) (day|week|month|year)s?\b"):
        start = today - timedelta(days=int(m[1]) * {"day": 1, "week": 7, "month": 30, "year": 365}[m[2].lower()])
    elif m := take(r"\b(?:in the )?last (week|month|year)\b"):
        start = today - timedelta(days={"week": 7, "month": 30, "year": 365}[m[1].lower()])
    elif m := take(r"\bthis year\b"):
        start = date(today.year, 1, 1)
    elif m := take(r"\b(since|after|from) (20\d\d)\b"):
        start = date(int(m[2]) + (m[1].lower() == "after"), 1, 1)
    elif m := take(r"\b(?:in )?(20\d\d)\b"):
        start, end = date(int(m[1]), 1, 1), date(int(m[1]), 12, 31)
    date_words = m[0].strip() if m else ""

    # Known words, longest phrase first ("Noyyal College" before "College").
    tokens = re.findall(r"[^\s,;]+", rest)
    keywords: list[str] = []
    longest = max((len(t.split()) for t in terms), default=1)
    single_words = [t for t, (f, _, _) in terms.items()
                    if " " not in t and len(t) >= 5 and f in ("cities", "activity_kinds", "person_types")]
    i = 0
    while i < len(tokens):
        for size in range(min(longest, len(tokens) - i), 0, -1):
            phrase = " ".join(tokens[i:i + size]).lower()
            if phrase in terms:
                add(terms[phrase], " ".join(tokens[i:i + size]))
                i += size
                break
        else:
            word = tokens[i]
            close = get_close_matches(word.lower(), single_words, n=1, cutoff=0.86) if len(word) >= 5 else []
            if close:
                add(terms[close[0]], word)
            elif word.lower() not in FILLER:
                keywords.append(word)
            i += 1

    if start:
        prefix = about or ("activity" if found.get("activity_kinds") else "joined")
        single[f"{prefix}_from"] = start
        if end:
            single[f"{prefix}_to"] = end
        understood.append({"text": date_words, "meaning": f"{prefix.capitalize()} date: {date_words}"})

    if keywords:
        understood.append({"text": " ".join(keywords), "meaning": f"Keyword: {' '.join(keywords)}"})
    result = PersonFilter(q=" ".join(keywords), **found, **single)
    return {"filter": result.model_dump(exclude_defaults=True, mode="json"), "understood": understood}


def understand(db: Session, user: User, text: str, today: date | None = None) -> dict[str, Iterable]:
    return parse(text, vocabulary(db, user), today or date.today())
