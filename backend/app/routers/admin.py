from fastapi import APIRouter, HTTPException
from pydantic import EmailStr, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from ..deps import DB, Admin
from ..models import Organization, OrgType, User
from ..reference import ROLES
from ..schemas import Strict
from ..scope import organization_scope
from ..security import hash_password
from ..services import audit

router = APIRouter(prefix="/admin", tags=["admin"])


class UserCreateIn(Strict):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=200)
    role: str
    organization_id: int | None = None
    department_id: int | None = None

    @field_validator("role")
    @classmethod
    def valid_role(cls, v: str) -> str:
        if v not in ROLES:
            raise ValueError(f"must be one of {', '.join(ROLES)}")
        return v


class UserUpdateIn(Strict):
    full_name: str | None = Field(None, min_length=2, max_length=120)
    role: str | None = None
    department_id: int | None = None
    is_active: bool | None = None
    password: str | None = Field(None, min_length=8, max_length=200)

    @field_validator("role")
    @classmethod
    def valid_role(cls, v: str | None) -> str | None:
        if v is not None and v not in ROLES:
            raise ValueError(f"must be one of {', '.join(ROLES)}")
        return v


class OrgCreateIn(Strict):
    kind: str
    parent_id: int | None = None
    type: str | None = None
    code: str = Field(min_length=2, max_length=20)
    name: str = Field(min_length=2, max_length=160)
    city: str | None = Field(None, max_length=80)

    @field_validator("kind")
    @classmethod
    def valid_kind(cls, v: str) -> str:
        if v not in ("organisation", "department"):
            raise ValueError("must be 'organisation' or 'department'")
        return v

    @field_validator("code")
    @classmethod
    def upper_code(cls, v: str) -> str:
        return v.strip().upper()


def _user_row(u: User, orgs: dict[int, Organization]) -> dict:
    return {
        "id": u.id,
        "email": u.email,
        "full_name": u.full_name,
        "role": u.role,
        "role_label": ROLES[u.role],
        "organization_id": u.organization_id,
        "organization": orgs[u.organization_id].name if u.organization_id in orgs else None,
        "department_id": u.department_id,
        "department": orgs[u.department_id].name if u.department_id in orgs else None,
        "is_active": u.is_active,
        "created_at": u.created_at,
    }


def _validate_user_scope(db: DB, actor: User, role: str, org_id: int | None, dept_id: int | None) -> None:
    if actor.role != "super_admin":
        if role == "super_admin":
            raise HTTPException(403, "Only a super admin can create or assign super_admin")
        if org_id != actor.organization_id:
            raise HTTPException(403, "You can only manage users in your own organisation")
    if role != "super_admin" and not org_id:
        raise HTTPException(422, "An organisation is required for this role")
    if role == "dept_staff" and not dept_id:
        raise HTTPException(422, "A department is required for department staff")
    if org_id:
        org = db.get(Organization, org_id)
        if not org or org.kind != "organisation":
            raise HTTPException(422, "Invalid organisation")
    if dept_id:
        dept = db.get(Organization, dept_id)
        if not dept or dept.kind != "department" or dept.parent_id != org_id:
            raise HTTPException(422, "Department does not belong to the chosen organisation")


@router.get("/users")
def list_users(db: DB, user: Admin):
    orgs = {o.id: o for o in db.scalars(select(Organization).where(organization_scope(user)))}
    query = select(User).order_by(User.id)
    if user.role != "super_admin":
        query = query.where(User.organization_id == user.organization_id)
    return [_user_row(u, orgs) for u in db.scalars(query)]


@router.post("/users", status_code=201)
def create_user(data: UserCreateIn, db: DB, user: Admin):
    org_id = None if data.role == "super_admin" else (data.organization_id or user.organization_id)
    dept_id = None if data.role == "super_admin" else data.department_id
    _validate_user_scope(db, user, data.role, org_id, dept_id)

    if db.scalar(select(User.id).where(func.lower(User.email) == data.email.lower())):
        raise HTTPException(409, "A user with this e-mail already exists")

    new_user = User(
        email=data.email.lower(),
        full_name=data.full_name,
        password_hash=hash_password(data.password),
        role=data.role,
        organization_id=org_id,
        department_id=dept_id,
        is_active=True,
    )
    db.add(new_user)
    db.flush()
    audit.record(
        db, user, "create_user", "user", new_user.id,
        organization_id=org_id, email=new_user.email, role=new_user.role,
    )
    db.commit()
    orgs = {o.id: o for o in db.scalars(select(Organization).where(organization_scope(user)))}
    return _user_row(new_user, orgs)


@router.patch("/users/{target_id}")
def update_user(target_id: int, data: UserUpdateIn, db: DB, user: Admin):
    target = db.get(User, target_id)
    if not target:
        raise HTTPException(404, "User not found")
    if user.role != "super_admin" and target.organization_id != user.organization_id:
        raise HTTPException(404, "User not found")
    if target.id == user.id and data.is_active is False:
        raise HTTPException(422, "You cannot deactivate your own account")

    new_role = data.role or target.role
    new_dept = data.department_id if data.department_id is not None else target.department_id
    if new_role == "super_admin":
        new_dept = None
    _validate_user_scope(db, user, new_role, target.organization_id, new_dept)

    changes: dict[str, str | bool | int | None] = {}
    if data.full_name is not None and data.full_name != target.full_name:
        target.full_name = data.full_name
        changes["full_name"] = data.full_name
    if data.role is not None and data.role != target.role:
        target.role = data.role
        changes["role"] = data.role
    if data.department_id is not None and data.department_id != target.department_id:
        target.department_id = data.department_id
        changes["department_id"] = data.department_id
    if data.is_active is not None and data.is_active != target.is_active:
        target.is_active = data.is_active
        changes["is_active"] = data.is_active
    if data.password:
        target.password_hash = hash_password(data.password)
        changes["password_reset"] = True

    if changes:
        audit.record(
            db, user, "update_user", "user", target.id,
            organization_id=target.organization_id, email=target.email, **changes,
        )
        db.commit()
    orgs = {o.id: o for o in db.scalars(select(Organization).where(organization_scope(user)))}
    return _user_row(target, orgs)


@router.get("/organizations")
def list_organizations(db: DB, user: Admin):
    rows = db.scalars(
        select(Organization).where(organization_scope(user)).order_by(Organization.kind, Organization.name)
    ).all()
    org_types = {t.code: t.label for t in db.scalars(select(OrgType))}
    return [
        {
            "id": o.id,
            "parent_id": o.parent_id,
            "kind": o.kind,
            "type": o.type,
            "type_label": org_types.get(o.type, o.type) if o.type else None,
            "code": o.code,
            "name": o.name,
            "city": o.city,
        }
        for o in rows
    ]


@router.post("/organizations", status_code=201)
def create_organization(data: OrgCreateIn, db: DB, user: Admin):
    if data.kind == "organisation":
        if user.role != "super_admin":
            raise HTTPException(403, "Only a super admin can create a new organisation")
        if not data.type or not db.get(OrgType, data.type):
            raise HTTPException(422, "Valid organisation type is required")
        district = db.scalar(select(Organization).where(Organization.kind == "district"))
        parent_id = district.id if district else None
        org_type = data.type
    else:
        parent_id = data.parent_id or user.organization_id
        if user.role != "super_admin" and parent_id != user.organization_id:
            raise HTTPException(403, "You can only add departments to your own organisation")
        parent = db.get(Organization, parent_id) if parent_id else None
        if not parent or parent.kind != "organisation":
            raise HTTPException(422, "Parent organisation not found")
        org_type = None

    org = Organization(
        parent_id=parent_id,
        kind=data.kind,
        type=org_type,
        code=data.code,
        name=data.name,
        city=data.city,
    )
    db.add(org)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, f"Code {data.code} already exists under this parent")
    audit.record(
        db, user, "create_organization", "organization", org.id,
        organization_id=org.id if org.kind == "organisation" else parent_id,
        kind=org.kind, code=org.code, name=org.name,
    )
    db.commit()
    return {
        "id": org.id, "parent_id": org.parent_id, "kind": org.kind,
        "type": org.type, "code": org.code, "name": org.name, "city": org.city,
    }
