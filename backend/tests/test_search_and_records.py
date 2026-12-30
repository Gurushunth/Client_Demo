from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pytest
from sqlalchemy import select

from app.models import Person, User
from app.services.smart import understand


@pytest.fixture
def smart(db):
    user = db.scalar(select(User).where(User.role == "super_admin"))
    return lambda text: understand(db, user, text, today=date(2026, 12, 15))["filter"]


def test_filters_combine(super_, search):
    wanted = dict(person_types=["student"], department_codes=["CSE"], cities=["Coimbatore"])
    both = search(super_, **wanted)
    assert 0 < both["total"] < search(super_, person_types=["student"])["total"]
    for row in both["rows"]:
        assert (row["person_type"], row["department_code"], row["city"]) == ("student", "CSE", "Coimbatore")


def test_activity_filter_uses_kind_and_date_of_the_same_event(super_, search):
    rows = search(super_, page_size=10, activity_kinds=["hackathon"], activity_from="2026-01-01")["rows"]
    assert rows
    for row in rows:
        events = super_.get(f"/api/persons/{row['id']}").json()["activities"]
        assert any(e["kind"] == "hackathon" and e["event_date"] >= "2026-01-01" for e in events)


def test_pages_do_not_overlap_and_sorting_works(super_):
    def page(number):
        body = {"page": number, "page_size": 50, "sort": "city", "descending": True}
        return super_.post("/api/persons/search", json=body).json()["rows"]

    first, second = page(1), page(2)
    assert not {r["id"] for r in first} & {r["id"] for r in second}
    cities = [r["city"] for r in first + second]
    assert cities == sorted(cities, reverse=True)
    assert super_.post("/api/persons/search", json={"sort": "password_hash"}).status_code == 422


def test_misspelt_names_are_found(super_, search):
    exact = search(super_, q="lavanya")
    typo = search(super_, q="lavnya")
    assert exact["total"] > 0 and exact["fuzzy_words"] == []
    assert typo["fuzzy_words"] == ["lavnya"]
    assert any("Lavanya" in r["full_name"] for r in typo["rows"][:5])


def test_wildcards_in_a_keyword_are_plain_text(super_, search):
    assert search(super_, q="%%%%", fuzzy="off")["total"] == 0


@pytest.mark.parametrize("text, expected", [
    ("CSE students Coimbatore hackathon",
     {"department_codes": ["CSE"], "person_types": ["student"], "cities": ["Coimbatore"],
      "activity_kinds": ["hackathon"]}),
    ("3rd year students with cgpa above 8.5 internship in 2026",
     {"class_years": ["3rd Year"], "person_types": ["student"], "min_cgpa": 8.5,
      "activity_kinds": ["internship"], "activity_from": "2026-01-01", "activity_to": "2026-12-31"}),
    ("class 10 pupils from pollachi", {"class_years": ["Class 10"], "person_types": ["student"],
                                       "cities": ["Pollachi"]}),
    ("drivers in logistics firms joined since 2024",
     {"person_types": ["driver"], "org_types": ["logistics"], "joined_from": "2024-01-01"}),
    ("python developers coimbatre", {"q": "python developers", "cities": ["Coimbatore"]}),
    ("IT company employees updated last 30 days",
     {"org_types": ["it_company"], "person_types": ["employee"], "updated_from": "2026-11-15"}),
    ("karthik", {"q": "karthik"}),
])
def test_smart_search_rules(smart, text, expected):
    assert smart(text) == expected


def test_smart_search_prefers_the_full_organisation_name(smart, db):
    result = smart("Noyyal College faculty")
    assert list(result) == ["organization_ids", "person_types"] and len(result["organization_ids"]) == 1


def test_saved_filters_belong_to_their_owner(org, viewer):
    saved = org.post("/api/saved-filters", json={"name": "Mine", "filters": {"q": "cse"}}).json()
    assert [f["name"] for f in org.get("/api/saved-filters").json()] == ["Mine"]
    assert viewer.get("/api/saved-filters").json() == []
    viewer.delete(f"/api/saved-filters/{saved['id']}")
    assert len(org.get("/api/saved-filters").json()) == 1


def test_create_edit_and_history(org, person_payload):
    payload = person_payload(org, full_name="  Zoya   Example ", attributes={"cgpa": "8.2", "skills": "SQL, React"})
    created = org.post("/api/persons", json=payload)
    assert created.status_code == 201, created.text
    person = created.json()
    assert person["full_name"] == "Zoya Example"
    assert person["attributes"] == {"cgpa": 8.2, "skills": ["SQL", "React"]}
    edited = org.put(f"/api/persons/{person['id']}", json=payload | {"city": "Erode", "version": 1})
    assert edited.json()["version"] == 2
    history = org.get(f"/api/persons/{person['id']}").json()["history"]
    assert history[0]["details"]["changes"]["city"] == {"from": "Coimbatore", "to": "Erode"}


def test_unknown_or_invalid_fields_are_refused(org, person_payload):
    for bad in ({"attributes": {"aadhaar": "1"}}, {"attributes": {"cgpa": 12}}, {"email": "nope"},
                {"phone": "12"}, {"date_of_birth": "2999-01-01"}, {"status": "gone"}):
        assert org.post("/api/persons", json=person_payload(org, **bad)).status_code == 422, bad


def test_two_simultaneous_edits_cannot_overwrite_each_other(org, person_payload):
    payload = person_payload(org, full_name="Version Check")
    person = org.post("/api/persons", json=payload).json()

    def save(city):
        return org.put(f"/api/persons/{person['id']}", json=payload | {"city": city, "version": 1})

    with ThreadPoolExecutor(2) as pool:
        answers = list(pool.map(save, ["Salem", "Karur"]))
    assert sorted(a.status_code for a in answers) == [200, 409]
    conflict = next(a for a in answers if a.status_code == 409).json()["detail"]
    winner = next(a for a in answers if a.status_code == 200).json()
    assert conflict["current"]["city"] == winner["city"]


def test_activities_are_added_and_never_repeated(org, search, db):
    person = search(org)["rows"][0]
    url = f"/api/persons/{person['id']}/activities"
    event = {"kind": "hackathon", "title": "Unit Test Hackathon", "event_date": "2026-10-01", "result": "Winner"}
    before = len(org.get(f"/api/persons/{person['id']}").json()["activities"])
    assert org.post(url, json=event).status_code == 201
    assert org.post(url, json=event | {"title": "UNIT test hackathon"}).status_code == 409
    assert org.post(url, json=event | {"event_date": "2026-11-01"}).status_code == 201
    assert len(org.get(f"/api/persons/{person['id']}").json()["activities"]) == before + 2


def test_generated_search_text_follows_edits(org, search, person_payload, db):
    payload = person_payload(org, full_name="Quixotica Searchable")
    person = org.post("/api/persons", json=payload).json()
    assert search(org, q="quixotica")["total"] == 1
    org.put(f"/api/persons/{person['id']}", json=payload | {"full_name": "Renamed Someone", "version": 1})
    assert search(org, q="quixotica", fuzzy="off")["total"] == 0
    assert db.get(Person, person["id"]).version == 2
