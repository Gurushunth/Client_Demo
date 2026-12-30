from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, Computed, Date, DateTime, Float, ForeignKey, Index,
    Integer, String, Text, UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

# Text that keyword search looks at. Phone and date of birth are left out on
# purpose: viewers only see them masked, so they must not be able to probe them.
SEARCH_SQL = (
    "lower(full_name || ' ' || person_code || ' ' || coalesce(email, '') || ' ' || city"
    " || ' ' || coalesce(attributes->>'roll_number', '')"
    " || ' ' || coalesce(attributes->>'employee_id', '')"
    " || ' ' || coalesce(attributes->>'designation', '')"
    " || ' ' || coalesce(attributes->>'programme', '')"
    " || ' ' || coalesce(attributes->>'specialisation', '')"
    " || ' ' || coalesce(attributes->>'skills', '')"
    " || ' ' || coalesce(attributes->>'vehicle_number', ''))"
)


def timestamp_now() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class OrgType(Base):
    """Organisation types are data, not code: add a row to support a new one."""

    __tablename__ = "org_types"
    code: Mapped[str] = mapped_column(String(30), primary_key=True)
    label: Mapped[str] = mapped_column(String(60))
    person_types: Mapped[list[str]] = mapped_column(JSONB)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class PersonType(Base):
    """`fields` describes the type-specific values kept in persons.attributes."""

    __tablename__ = "person_types"
    code: Mapped[str] = mapped_column(String(30), primary_key=True)
    label: Mapped[str] = mapped_column(String(60))
    plural: Mapped[str] = mapped_column(String(60))
    fields: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class Organization(Base):
    """District > organisation > department, in one self-referencing table."""

    __tablename__ = "organizations"
    __table_args__ = (
        CheckConstraint("kind in ('district','organisation','department')", name="ck_org_kind"),
        CheckConstraint("(kind = 'organisation') = (type is not null)", name="ck_org_type"),
        CheckConstraint("(kind = 'district') = (parent_id is null)", name="ck_org_parent"),
        UniqueConstraint("parent_id", "code", name="uq_org_parent_code"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("organizations.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    type: Mapped[str | None] = mapped_column(ForeignKey("org_types.code"))
    code: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(160))
    city: Mapped[str | None] = mapped_column(String(80))


class Person(Base):
    __tablename__ = "persons"
    __table_args__ = (
        CheckConstraint(
            "status in ('active','inactive','on_leave','alumni')", name="ck_person_status"
        ),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    person_code: Mapped[str] = mapped_column(String(40), unique=True)
    full_name: Mapped[str] = mapped_column(String(160))
    email: Mapped[str | None] = mapped_column(String(254))
    phone: Mapped[str | None] = mapped_column(String(20))
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    gender: Mapped[str | None] = mapped_column(String(20))
    address: Mapped[str | None] = mapped_column(String(300))
    city: Mapped[str] = mapped_column(String(80))
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"))
    department_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"))
    person_type: Mapped[str] = mapped_column(ForeignKey("person_types.code"))
    status: Mapped[str] = mapped_column(String(20), default="active")
    joined_on: Mapped[date | None] = mapped_column(Date)
    attributes: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = timestamp_now()
    updated_at: Mapped[datetime] = timestamp_now()
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    merged_into_id: Mapped[int | None] = mapped_column(ForeignKey("persons.id"))
    search_text: Mapped[str] = mapped_column(
        Text, Computed(SEARCH_SQL, persisted=True), deferred=True
    )

    organization: Mapped[Organization] = relationship(foreign_keys=[organization_id])
    department: Mapped[Organization] = relationship(foreign_keys=[department_id])


class Activity(Base):
    """One row per event. Rows are only ever added, never overwritten."""

    __tablename__ = "activities"
    __table_args__ = (
        Index("uq_activity_event", "person_id", "kind", text("lower(title)"), "event_date", unique=True),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("persons.id"))
    kind: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(200))
    organiser: Mapped[str | None] = mapped_column(String(160))
    event_date: Mapped[date] = mapped_column(Date)
    result: Mapped[str | None] = mapped_column(String(120))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = timestamp_now()


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "role in ('super_admin','org_admin','dept_staff','viewer')", name="ck_user_role"
        ),
        # Nobody but a super admin can exist without a scope.
        CheckConstraint("role = 'super_admin' or organization_id is not null", name="ck_user_org"),
        CheckConstraint("role <> 'dept_staff' or department_id is not null", name="ck_user_dept"),
        Index("uq_user_email", text("lower(email)"), unique=True),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(254))
    full_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20))
    organization_id: Mapped[int | None] = mapped_column(ForeignKey("organizations.id"))
    department_id: Mapped[int | None] = mapped_column(ForeignKey("organizations.id"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = timestamp_now()


class UserSession(Base):
    """Only a hash of the cookie is stored, so a database leak exposes no session."""

    __tablename__ = "user_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = timestamp_now()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LoginFailure(Base):
    __tablename__ = "login_failures"
    __table_args__ = (Index("ix_login_failures_key_at", "key", "at"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    key: Mapped[str] = mapped_column(String(320))
    at: Mapped[datetime] = timestamp_now()


class SavedFilter(Base):
    __tablename__ = "saved_filters"
    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_saved_filter_name"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(80))
    filters: Mapped[dict[str, Any]] = mapped_column(JSONB)
    pinned: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = timestamp_now()


class EmailTemplate(Base):
    __tablename__ = "email_templates"
    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_email_template_name"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    organization_id: Mapped[int | None] = mapped_column(ForeignKey("organizations.id"))
    name: Mapped[str] = mapped_column(String(100))
    subject: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = timestamp_now()
    updated_at: Mapped[datetime] = timestamp_now()


class EmailCampaign(Base):
    __tablename__ = "email_campaigns"
    __table_args__ = (
        UniqueConstraint("created_by", "idempotency_key", name="uq_campaign_idempotency"),
        Index("ix_campaign_content", "content_hash"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    organization_id: Mapped[int | None] = mapped_column(ForeignKey("organizations.id"))
    idempotency_key: Mapped[str] = mapped_column(String(64))
    content_hash: Mapped[str] = mapped_column(String(64))
    subject: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    selected_count: Mapped[int] = mapped_column(Integer)
    duplicate_count: Mapped[int] = mapped_column(Integer)
    no_email_count: Mapped[int] = mapped_column(Integer)
    already_sent_count: Mapped[int] = mapped_column(Integer)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = timestamp_now()


class EmailDelivery(Base):
    """The outbox: one row per address per campaign, processed by the worker."""

    __tablename__ = "email_deliveries"
    __table_args__ = (
        CheckConstraint(
            "status in ('queued','sending','sent','failed','needs_review')", name="ck_delivery_status"
        ),
        # The guarantee behind "never twice": the database itself refuses a second row.
        Index("uq_delivery_campaign_email", "campaign_id", text("lower(email)"), unique=True),
        Index("ix_delivery_queue", "next_attempt_at", "id", postgresql_where=text("status = 'queued'")),
        Index("ix_delivery_sending", "locked_at", postgresql_where=text("status = 'sending'")),
        Index("ix_delivery_email", text("lower(email)")),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("email_campaigns.id"))
    person_id: Mapped[int] = mapped_column(ForeignKey("persons.id"))
    email: Mapped[str] = mapped_column(String(254))
    status: Mapped[str] = mapped_column(String(20), default="queued")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime] = timestamp_now()
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    claim_token: Mapped[str | None] = mapped_column(String(36))
    last_error: Mapped[str | None] = mapped_column(String(500))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ExportLog(Base):
    __tablename__ = "export_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    organization_id: Mapped[int | None] = mapped_column(ForeignKey("organizations.id"))
    format: Mapped[str] = mapped_column(String(10))
    columns: Mapped[list[str]] = mapped_column(JSONB)
    filters: Mapped[dict[str, Any]] = mapped_column(JSONB)
    masked: Mapped[bool] = mapped_column(Boolean)
    status: Mapped[str] = mapped_column(String(20), default="started")
    row_count: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = timestamp_now()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DuplicatePair(Base):
    __tablename__ = "duplicate_pairs"
    __table_args__ = (
        CheckConstraint("person_a_id < person_b_id", name="ck_pair_order"),
        CheckConstraint("status in ('pending','merged','dismissed')", name="ck_pair_status"),
        UniqueConstraint("person_a_id", "person_b_id", name="uq_pair"),
        Index("ix_pair_pending", "score", postgresql_where=text("status = 'pending'")),
        Index("ix_pair_b", "person_b_id"),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    person_a_id: Mapped[int] = mapped_column(ForeignKey("persons.id"))
    person_b_id: Mapped[int] = mapped_column(ForeignKey("persons.id"))
    score: Mapped[float] = mapped_column(Float)
    reasons: Mapped[dict[str, Any]] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    created_at: Mapped[datetime] = timestamp_now()
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuditLog(Base):
    """Append-only: a trigger rejects UPDATE and DELETE."""

    __tablename__ = "audit_log"
    __table_args__ = (
        Index("ix_audit_entity", "entity_type", "entity_id"),
        Index("ix_audit_at", "at"),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    at: Mapped[datetime] = timestamp_now()
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    organization_id: Mapped[int | None] = mapped_column(ForeignKey("organizations.id"))
    action: Mapped[str] = mapped_column(String(40))
    entity_type: Mapped[str] = mapped_column(String(30))
    entity_id: Mapped[int | None] = mapped_column(BigInteger)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
