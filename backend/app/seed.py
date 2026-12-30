"""Fill an empty database with a fictional district.

    python -m app.seed            seed if the database is empty
    python -m app.seed --reset    delete everything and seed again

All people are invented. E-mails use example.com, phone numbers start with 555
(Indian mobile numbers start with 6-9, so none can be real) and vehicle numbers
use the unassigned region code TN-00.
"""

import random
import sys
import time
from collections import Counter
from datetime import date, datetime, timedelta, timezone

import psycopg
from psycopg.types.json import Jsonb

from . import seed_data as words
from .config import get_settings
from .db import SessionLocal
from .reference import ORG_TYPES, PERSON_TYPES
from .security import hash_password
from .services import duplicates

# Fixed, so that the same seed always produces the same data.
TODAY = date(2026, 12, 15)

ORG_PLAN = [  # type, names, suffix, city spread, share of all people
    ("school", words.SCHOOL_WORDS, "School", 32),
    ("college", words.COLLEGE_WORDS, "College of Engineering", 26),
    ("university", words.UNIVERSITY_WORDS, "University", 14),
    ("it_company", words.IT_WORDS, "Technologies", 11),
    ("industry", words.INDUSTRY_WORDS, "", 10),
    ("logistics", words.LOGISTICS_WORDS, "", 7),
]
ACTIVITY_MIX = {
    "school": [("competition", 6), ("workshop", 3), ("training", 1)],
    "higher": [("hackathon", 4), ("internship", 4), ("certification", 4), ("workshop", 3), ("competition", 1)],
    "faculty": [("training", 4), ("workshop", 4), ("certification", 3)],
    "it_company": [("certification", 6), ("training", 3), ("hackathon", 2), ("workshop", 2)],
    "work": [("training", 7), ("certification", 2), ("workshop", 1)],
}


def weighted(rng: random.Random, options: list[tuple]) -> str:
    return rng.choices([o[0] for o in options], [o[-1] for o in options])[0]


def spelling_variation(rng: random.Random, name: str) -> str:
    """The kind of difference two clerks would introduce for the same person."""
    first, _, last = name.partition(" ")
    swaps = [("th", "t"), ("sh", "s"), ("ksh", "x"), ("ee", "i"), ("oo", "u"), ("v", "w"), ("y", "i"),
             ("nn", "n"), ("ss", "s"), ("aa", "a"), ("dh", "d"), ("kum", "kkum"), ("ram", "raam"),
             ("an", "en"), ("i", "ee")]
    choice = rng.random()
    if choice < 0.15 and last:
        return f"{first} {last[0]}"
    if choice < 0.25 and last:
        return f"{last} {first}"
    rng.shuffle(swaps)
    for old, new in swaps:
        at = name.lower().find(old, 1)
        if at > 0:
            return name[:at] + new + name[at + len(old):]
    return first + first[-1] + (f" {last}" if last else "")


class Generator:
    def __init__(self, total: int, seed: int):
        self.rng = random.Random(seed)
        self.total = total
        self.orgs: list[tuple] = []
        self.people: list[dict] = []
        self.activities: list[tuple] = []
        self.departments: dict[int, list[tuple[int, str, int]]] = {}
        self.org_people = Counter()

    def build(self) -> None:
        self.build_organisations()
        near_duplicates = max(1, self.total // 100)
        base = self.total - near_duplicates
        orgs = [o for o in self.orgs if o[2] == "organisation"]
        shares = {t: share for t, _, _, share in ORG_PLAN}
        per_type = Counter(o[3] for o in orgs)
        weights = [shares[o[3]] / per_type[o[3]] * self.rng.uniform(0.6, 1.4) for o in orgs]
        for org in self.rng.choices(orgs, weights, k=base):
            self.add_person(org)
        self.share_family_contacts()
        for person in self.people:
            self.add_activities(person)
        self.add_near_duplicates(near_duplicates)

    def build_organisations(self) -> None:
        self.orgs.append((1, None, "district", None, "KOVAI", "Kovai Demo District", "Coimbatore"))
        next_id = 2
        codes = set()
        for org_type, names, suffix, _ in ORG_PLAN:
            for raw in names:
                name = f"{raw.replace('_', ' ')} {suffix}".strip()
                stem = "".join(w[0] for w in name.upper().split() if w != "OF")
                code = (stem if len(stem) > 2 else name[:3].upper())[:4]
                while code in codes:
                    code = code[:3] + str(self.rng.randint(2, 99))
                codes.add(code)
                org_id, next_id = next_id, next_id + 1
                city = weighted(self.rng, words.CITIES[:9])
                self.orgs.append((org_id, 1, "organisation", org_type, code, name, city))
                self.departments[org_id] = []
                for dept_code, dept_name, share in words.DEPARTMENTS[org_type]:
                    self.orgs.append((next_id, org_id, "department", None, dept_code, dept_name, city))
                    self.departments[org_id].append((next_id, dept_code, share))
                    next_id += 1

    def past_date(self, max_years: float, min_years: float = 0) -> date:
        return TODAY - timedelta(days=self.rng.randint(int(min_years * 365), int(max_years * 365)))

    def add_person(self, org: tuple) -> None:
        rng = self.rng
        org_id, _, _, org_type, org_code, _, org_city = org
        dept_id, dept, _ = rng.choices(
            self.departments[org_id], [d[2] for d in self.departments[org_id]])[0]
        n = len(self.people) + 1
        self.org_people[org_id] += 1
        serial = self.org_people[org_id]

        if dept == "ADMIN":
            kind = "staff"
        elif org_type in ("school", "college", "university"):
            kind = "student" if rng.random() < 0.92 else "faculty"
        elif dept == "FLEET":
            kind = "driver" if rng.random() < 0.88 else "employee"
        elif org_type == "industry" and dept == "STORES":
            kind = "driver" if rng.random() < 0.3 else "employee"
        else:
            kind = "employee"

        female = rng.random() < (0.06 if kind == "driver" else 0.48)
        name = f"{rng.choice(words.FEMALE if female else words.MALE)} {rng.choice(words.SURNAMES)}"
        gender = "Other" if rng.random() < 0.004 else ("Female" if female else "Male")
        city = org_city if rng.random() < 0.55 else weighted(rng, words.CITIES)

        if kind == "student":
            dob, joined, status, attributes = self.student(org_type, dept, org_code, serial)
        else:
            dob, joined, status, attributes = self.worker(kind, org_type, dept, org_code, serial)

        self.people.append({
            "id": n, "person_code": f"{org_code}-{n:06d}", "full_name": name,
            "email": f"{name.lower().replace(' ', '.')}{n}@example.com" if rng.random() > 0.02 else None,
            "phone": f"555{n * 7919 % 10_000_000:07d}",
            "dob": dob, "gender": gender,
            "address": f"{rng.randint(1, 240)}, {rng.choice(words.AREAS).replace('_', ' ')}, {city}",
            "city": city, "org": org_id, "dept": dept_id, "type": kind, "status": status,
            "joined": joined, "attributes": attributes,
            "updated": datetime.combine(self.past_date(1.5), datetime.min.time(), timezone.utc)
                       + timedelta(minutes=rng.randint(180, 780)),
            "org_type": org_type,
        })

    def student(self, org_type: str, dept: str, org_code: str, serial: int):
        rng = self.rng
        if org_type == "school":
            low, high = {"PRIM": (1, 5), "MID": (6, 8), "SEC": (9, 10), "HSEC": (11, 12)}[dept]
            grade = rng.randint(low, high)
            age, class_year, since = 5.5 + grade, f"Class {grade}", rng.randint(0, min(grade - 1, 6))
            programme = {"PRIM": "Primary", "MID": "Middle", "SEC": "Secondary"}.get(
                dept, rng.choice(["Science", "Commerce", "Arts"]))
        else:
            years = 2 if dept == "MBA" else 3 if dept in ("COMM", "MATH", "PHY") else 4
            since = rng.randint(0, years - 1)
            class_year = ["1st Year", "2nd Year", "3rd Year", "4th Year"][since]
            age = (21.5 if dept == "MBA" else 17.8) + since
            degree = {"MBA": "MBA", "COMM": "B.Com", "MATH": "B.Sc", "PHY": "B.Sc", "LAW": "LL.B",
                      "BIO": "B.Tech", "DS": "B.Tech"}.get(dept, "B.E")
            programme = f"{degree} {dept}" if dept != "MBA" else "MBA"
        joined = date(TODAY.year - since, 6, rng.randint(1, 28))
        attributes = {
            "roll_number": f"{joined.year % 100}{org_code}{dept}{serial:04d}",
            "class_year": class_year, "section": rng.choice("ABCD"), "programme": programme,
            "guardian_name": f"{rng.choice(words.MALE + words.FEMALE)} {rng.choice(words.SURNAMES)}",
            "residence": "Hostel" if org_type != "school" and rng.random() < 0.35 else "Day scholar",
        }
        if org_type != "school":
            attributes["cgpa"] = round(min(9.9, max(4.5, rng.gauss(7.6, 0.95))), 2)
            attributes["skills"] = self.skills(dept)
        status = "active" if rng.random() < 0.95 else rng.choice(["inactive", "alumni", "alumni"])
        return self.past_date(age + 1, age), joined, status, attributes

    def worker(self, kind: str, org_type: str, dept: str, org_code: str, serial: int):
        rng = self.rng
        experience = min(35, int(rng.expovariate(1 / 7)))
        age = 22 + experience + rng.randint(0, 6)
        in_org = rng.uniform(0.05, max(0.5, experience * 0.8))
        attributes = {"employee_id": f"{org_code}E{serial:05d}", "experience_years": experience}
        if kind == "driver":
            attributes |= {
                "vehicle_number": f"TN-00-{rng.choice('ABCDEFGH')}{rng.choice('ABCDEFGH')}-{rng.randint(1000, 9999)}",
                "vehicle_type": rng.choice(["Light truck", "Heavy truck", "Van", "Container", "Tanker"]),
                "route": f"{rng.choice(words.CITIES)[0]} - {rng.choice(words.CITIES)[0]}",
                "shift": rng.choice(["Day", "Night", "Rotational"]),
            }
        else:
            key = "staff" if kind == "staff" else dept
            if kind == "faculty":
                key = "faculty" if org_type == "school" else "professor"
            titles = [t for t, least in words.DESIGNATIONS[key] if experience >= least]
            attributes["designation"] = titles[-1]
            if kind == "faculty":
                attributes |= {
                    "qualification": rng.choice(["B.Ed", "M.Sc B.Ed", "M.A B.Ed"] if org_type == "school"
                                                else ["M.E", "M.Tech", "Ph.D", "Ph.D"]),
                    "specialisation": rng.choice(["Tamil", "English", "Mathematics", "Science", "Social Science"])
                    if org_type == "school" else rng.choice(self.skill_pool(dept)),
                    "skills": self.skills(dept),
                }
            elif kind == "employee":
                attributes |= {
                    "grade": f"G{min(8, 1 + experience // 4)}", "skills": self.skills(dept),
                    "work_mode": rng.choice(["Hybrid", "Remote", "On-site"]) if org_type == "it_company"
                    else "On-site",
                }
            else:
                attributes["shift"] = rng.choice(["Day", "General"])
        status = rng.choices(["active", "inactive", "on_leave"], [92, 5, 3])[0]
        return self.past_date(age + 1, age), self.past_date(in_org), status, attributes

    @staticmethod
    def skill_pool(dept: str) -> list[str]:
        return words.SKILLS[words.DEPT_SKILLS.get(dept, "general")]

    def skills(self, dept: str) -> list[str]:
        return sorted(self.rng.sample(self.skill_pool(dept), self.rng.randint(2, 4)))

    def share_family_contacts(self) -> None:
        """Brothers and sisters who gave the same family phone and e-mail.

        They are not duplicates, but they must receive a message only once.
        """
        students = [p for p in self.people if p["type"] == "student" and p["email"]]
        for _ in range(len(students) // 100):
            elder, younger = self.rng.sample(students, 2)
            surname = elder["full_name"].split()[-1]
            younger["full_name"] = f"{younger['full_name'].split()[0]} {surname}"
            for key in ("phone", "email", "address", "city"):
                younger[key] = elder[key]

    def add_activities(self, person: dict) -> None:
        rng = self.rng
        if rng.random() > 0.68:
            return
        if person["type"] == "student":
            mix = ACTIVITY_MIX["school" if person["org_type"] == "school" else "higher"]
        elif person["type"] == "faculty":
            mix = ACTIVITY_MIX["faculty"]
        else:
            mix = ACTIVITY_MIX["it_company" if person["org_type"] == "it_company" else "work"]
        for _ in range(min(6, 1 + int(rng.expovariate(0.8)))):
            self.add_event(person, weighted(rng, mix))

    def add_event(self, person: dict, kind: str) -> None:
        rng = self.rng
        titles, results = words.EVENTS[kind]
        since = min(int(3.5 * 365), max(1, (TODAY - person["joined"]).days))
        when = TODAY - timedelta(days=rng.randrange(since))
        organiser = rng.choice(["Kovai Demo District", "Skill Mission Demo", "Industry Forum Demo",
                                "Host organisation"])
        self.activities.append(
            (person["id"], kind, rng.choice(titles), organiser, when, rng.choice(results)))

    def add_near_duplicates(self, count: int) -> None:
        """About 1%: same phone and date of birth, name spelled differently."""
        rng = self.rng
        for original in rng.sample(self.people, count):
            n = len(self.people) + 1
            copy = dict(original, id=n)
            copy["person_code"] = f"{original['person_code'].split('-')[0]}-{n:06d}"
            copy["full_name"] = spelling_variation(rng, original["full_name"])
            if rng.random() < 0.4 or not original["email"]:
                copy["email"] = f"{copy['full_name'].lower().replace(' ', '.')}{n}@example.com"
            elif rng.random() < 0.3:
                copy["email"] = original["email"].capitalize()
            copy["updated"] = original["updated"] - timedelta(days=rng.randint(5, 200))
            self.people.append(copy)
            if rng.random() < 0.7:
                self.add_activities(copy)


def is_empty(conn: psycopg.Connection) -> bool:
    return conn.execute("select not exists (select 1 from organizations)").fetchone()[0]


def copy_rows(cur: psycopg.Cursor, table: str, columns: str, rows) -> None:
    with cur.copy(f"copy {table} ({columns}) from stdin") as copy:
        for row in rows:
            copy.write_row(row)


def demo_users(gen: Generator) -> list[tuple]:
    settings = get_settings()
    # The largest college is used for the scoped accounts.
    colleges = [o for o in gen.orgs if o[3] == "college"]
    org_id = max(colleges, key=lambda o: gen.org_people[o[0]])[0]
    cse = next(d[0] for d in gen.departments[org_id] if d[1] == "CSE")
    return [
        ("superadmin@example.com", "Demo Super Admin", "super_admin", None, None,
         settings.demo_super_admin_password),
        ("orgadmin@example.com", "Demo Organisation Admin", "org_admin", org_id, None,
         settings.demo_org_admin_password),
        ("deptstaff@example.com", "Demo Department Staff", "dept_staff", org_id, cse,
         settings.demo_dept_staff_password),
        ("viewer@example.com", "Demo Viewer", "viewer", org_id, None, settings.demo_viewer_password),
    ]


def seed(conn: psycopg.Connection, total: int, random_seed: int) -> None:
    started = time.perf_counter()
    gen = Generator(total, random_seed)
    gen.build()
    print(f"generated {len(gen.people):,} people and {len(gen.activities):,} activities "
          f"in {time.perf_counter() - started:.1f}s", flush=True)
    with conn.transaction(), conn.cursor() as cur:
        copy_rows(cur, "org_types", "code, label, person_types, sort_order",
                  ((c, label, Jsonb(p), i) for i, (c, label, p) in enumerate(ORG_TYPES)))
        copy_rows(cur, "person_types", "code, label, plural, fields, sort_order",
                  ((c, label, plural, Jsonb(f), i) for i, (c, label, plural, f) in enumerate(PERSON_TYPES)))
        copy_rows(cur, "organizations", "id, parent_id, kind, type, code, name, city", gen.orgs)
        copy_rows(
            cur, "persons",
            "id, person_code, full_name, email, phone, date_of_birth, gender, address, city, "
            "organization_id, department_id, person_type, status, joined_on, attributes, version, "
            "created_at, updated_at",
            ((p["id"], p["person_code"], p["full_name"], p["email"], p["phone"], p["dob"], p["gender"],
              p["address"], p["city"], p["org"], p["dept"], p["type"], p["status"], p["joined"],
              Jsonb(p["attributes"]), 1, p["updated"], p["updated"]) for p in gen.people))
        cur.execute("create temp table new_activities (like activities) on commit drop")
        cur.execute("alter table new_activities alter id drop not null, alter created_at drop not null")
        copy_rows(cur, "new_activities", "person_id, kind, title, organiser, event_date, result",
                  gen.activities)
        cur.execute(
            "insert into activities (person_id, kind, title, organiser, event_date, result, created_at) "
            "select person_id, kind, title, organiser, event_date, result, event_date + time '10:00' "
            "from new_activities on conflict do nothing")
        cur.executemany(
            "insert into users (email, full_name, role, organization_id, department_id, password_hash, "
            "is_active) values (%s, %s, %s, %s, %s, %s, true)",
            [(*u[:5], hash_password(u[5])) for u in demo_users(gen)])
        cur.execute("select setval('person_code_seq', %s)", (len(gen.people),))
        for table in ("persons", "organizations"):
            cur.execute(f"select setval(pg_get_serial_sequence('{table}', 'id'), max(id)) from {table}")
    conn.execute("analyze")
    with SessionLocal() as db:
        pairs = duplicates.scan_all(db)
        db.commit()
    print(f"duplicate check found {pairs:,} pairs to review", flush=True)
    print(f"database seeded in {time.perf_counter() - started:.1f}s", flush=True)


def reset(conn: psycopg.Connection) -> None:
    tables = [r[0] for r in conn.execute(
        "select tablename from pg_tables where schemaname = 'public' and tablename <> 'alembic_version'")]
    conn.execute(f"truncate {', '.join(tables)} restart identity cascade")


def connect() -> psycopg.Connection:
    s = get_settings()
    return psycopg.connect(host=s.postgres_host, port=s.postgres_port, user=s.postgres_user,
                           password=s.postgres_password, dbname=s.postgres_db, autocommit=True)


def main() -> None:
    settings = get_settings()
    settings.check_placeholders()
    with connect() as conn:
        if "--reset" in sys.argv:
            reset(conn)
        if not is_empty(conn):
            print("database already has data, nothing to seed")
            return
        seed(conn, settings.seed_persons, settings.seed_random)


if __name__ == "__main__":
    main()
