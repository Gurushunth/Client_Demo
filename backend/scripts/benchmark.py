"""Measure search on the full data, through the same code the API uses.

    docker compose exec api python scripts/benchmark.py
    docker compose exec api python scripts/benchmark.py --compare-without-indexes

The comparison drops the search indexes inside a transaction and rolls it back.
"""

import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import func, select, text  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.models import Person, User  # noqa: E402
from app.schemas import PersonFilter  # noqa: E402
from app.services.people import build_query, order, with_organisations  # noqa: E402

RUNS = 5
CASES = [
    ("First page, no filter", {}, None, 1),
    ("Last page, no filter", {}, None, 3390),
    ("Newest changes first", {}, "updated_at", 1),
    ("Name: karthik", {"q": "karthik"}, None, 1),
    ("Misspelt name: karthick", {"q": "karthick"}, None, 1),
    ("Two misspelt words: lavnya coimbatre", {"q": "lavnya coimbatre"}, None, 1),
    ("Skill and name: python priya", {"q": "python priya"}, None, 1),
    ("Phone number", {"q": "5552150009"}, None, 1),
    ("CSE students, Coimbatore, hackathon",
     {"department_codes": ["CSE"], "person_types": ["student"], "cities": ["Coimbatore"],
      "activity_kinds": ["hackathon"]}, None, 1),
    ("College 3rd years, CGPA 8+, internship in 2026",
     {"org_types": ["college"], "class_years": ["3rd Year"], "min_cgpa": 8,
      "activity_kinds": ["internship"], "activity_from": "2026-01-01"}, "full_name", 1),
    ("Everything active, sorted by organisation", {"statuses": ["active"]}, "organization", 1),
]


def measure(db, user) -> dict[str, tuple[int, float, float]]:
    results = {}
    for name, filters, sort, page in CASES:
        times = []
        for _ in range(RUNS):
            started = time.perf_counter()
            query = build_query(db, user, PersonFilter(**filters))
            total = db.scalar(select(func.count()).select_from(query.statement.subquery()))
            statement = with_organisations(order(query, sort, descending=sort == "updated_at"))
            db.scalars(statement.limit(25).offset((page - 1) * 25)).all()
            times.append((time.perf_counter() - started) * 1000)
            db.expunge_all()
        results[name] = (total, statistics.median(times), max(times))
    return results


def main() -> None:
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.role == "super_admin"))
        people = db.scalar(select(func.count()).select_from(Person))
        after = measure(db, user)
        before = None
        if "--compare-without-indexes" in sys.argv:
            names = db.scalars(text(
                "select indexname from pg_indexes where schemaname = 'public' "
                "and (indexname like 'ix_person_%' or indexname like 'ix_activity_%')")).all()
            for name in names:
                db.execute(text(f'drop index "{name}"'))
            before = measure(db, user)
            db.rollback()
    print(f"{people:,} people; median of {RUNS} runs; count + page of 25; times in ms\n")
    head = f"{'Search':<50}{'Matches':>9}{'Median':>9}{'Slowest':>9}"
    print(head + (f"{'No index':>10}" if before else ""))
    for name, (total, median, worst) in after.items():
        line = f"{name:<50}{total:>9,}{median:>9.0f}{worst:>9.0f}"
        print(line + (f"{before[name][1]:>10.0f}" if before else ""))
    slowest = max(worst for _, _, worst in after.values())
    print(f"\nSlowest single search: {slowest:.0f} ms. Target: under 1,000 ms. "
          f"{'PASS' if slowest < 1000 else 'FAIL'}")


if __name__ == "__main__":
    main()
