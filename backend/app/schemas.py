from datetime import date
from typing import Any, Literal

from pydantic import (
    BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator,
)

from .reference import ACTIVITY_KINDS, GENDERS, STATUSES

MAX_SELECTED_IDS = 5000


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class LoginIn(Strict):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)


class PersonFilter(Strict):
    q: str = Field("", max_length=200)
    fuzzy: Literal["auto", "on", "off"] = "auto"
    organization_ids: list[int] = Field([], max_length=200)
    org_types: list[str] = Field([], max_length=50)
    department_codes: list[str] = Field([], max_length=100)
    person_types: list[str] = Field([], max_length=50)
    class_years: list[str] = Field([], max_length=50)
    cities: list[str] = Field([], max_length=100)
    statuses: list[str] = Field([], max_length=10)
    activity_kinds: list[str] = Field([], max_length=20)
    activity_from: date | None = None
    activity_to: date | None = None
    joined_from: date | None = None
    joined_to: date | None = None
    updated_from: date | None = None
    updated_to: date | None = None
    min_cgpa: float | None = Field(None, ge=0, le=10)


class SearchIn(Strict):
    filter: PersonFilter = PersonFilter()
    page: int = Field(1, ge=1, le=100_000)
    page_size: int = Field(25, ge=1, le=100)
    sort: str | None = None
    descending: bool = False


class Selection(Strict):
    """Either hand-picked rows or "everything that matches this filter"."""

    ids: list[int] | None = Field(None, min_length=1, max_length=MAX_SELECTED_IDS)
    filter: PersonFilter | None = None

    @model_validator(mode="after")
    def exactly_one(self):
        if (self.ids is None) == (self.filter is None):
            raise ValueError("Send either ids or filter")
        return self


class PersonIn(Strict):
    full_name: str = Field(max_length=160)
    email: EmailStr | None = None
    phone: str | None = None
    date_of_birth: date | None = None
    gender: str | None = None
    address: str | None = Field(None, max_length=300)
    city: str = Field(max_length=80)
    organization_id: int
    department_id: int
    person_type: str
    status: str = "active"
    joined_on: date | None = None
    attributes: dict[str, Any] = {}

    @field_validator("email", "phone", "gender", "address", "date_of_birth", "joined_on", mode="before")
    @classmethod
    def blank_is_none(cls, value):
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("full_name", "city")
    @classmethod
    def single_spaces(cls, value: str) -> str:
        value = " ".join(value.split())
        if len(value) < 2:
            raise ValueError("is required (at least 2 letters)")
        return value

    @field_validator("phone")
    @classmethod
    def digits_only(cls, value):
        if value is not None and not (value.isascii() and value.isdigit() and 7 <= len(value) <= 15):
            raise ValueError("must be 7 to 15 digits, without spaces or signs")
        return value

    @field_validator("status")
    @classmethod
    def known_status(cls, value):
        if value not in STATUSES:
            raise ValueError(f"must be one of {', '.join(STATUSES)}")
        return value

    @field_validator("gender")
    @classmethod
    def known_gender(cls, value):
        if value is not None and value not in GENDERS:
            raise ValueError(f"must be one of {', '.join(GENDERS)}")
        return value

    @field_validator("date_of_birth")
    @classmethod
    def plausible_birth(cls, value):
        if value and not (date(1900, 1, 1) <= value <= date.today()):
            raise ValueError("must be between 1900 and today")
        return value


class PersonCreate(PersonIn):
    confirm_not_duplicate: bool = False


class PersonUpdate(PersonIn):
    version: int


class ActivityIn(Strict):
    kind: str
    title: str = Field(min_length=2, max_length=200)
    organiser: str | None = Field(None, max_length=160)
    event_date: date
    result: str | None = Field(None, max_length=120)

    @field_validator("kind")
    @classmethod
    def known_kind(cls, value):
        if value not in ACTIVITY_KINDS:
            raise ValueError(f"must be one of {', '.join(ACTIVITY_KINDS)}")
        return value


class SavedFilterIn(Strict):
    name: str = Field(min_length=1, max_length=80)
    filters: PersonFilter
    pinned: bool = False


class SmartIn(Strict):
    text: str = Field(max_length=200)


class BulkActivityIn(Strict):
    selection: Selection
    activity: ActivityIn


class BulkStatusIn(Strict):
    selection: Selection
    status: str

    @field_validator("status")
    @classmethod
    def known_status(cls, value):
        if value not in STATUSES:
            raise ValueError(f"must be one of {', '.join(STATUSES)}")
        return value
