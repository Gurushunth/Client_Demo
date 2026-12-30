from typing import Annotated

from fastapi import APIRouter, Cookie, Header, HTTPException, Request, Response
from sqlalchemy import func, select

from ..config import get_settings
from ..deps import COOKIE_NAME, DB, CurrentUser
from ..models import Organization, User
from ..reference import ROLES
from ..schemas import LoginIn
from ..scope import is_masked
from ..security import (
    clear_failures, create_session, end_session, record_failure, too_many_failures, verify_password,
)
from ..services import audit

router = APIRouter(prefix="/auth", tags=["auth"])


def user_out(db, user: User) -> dict:
    org = db.get(Organization, user.organization_id) if user.organization_id else None
    dept = db.get(Organization, user.department_id) if user.department_id else None
    return {
        "id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role,
        "role_label": ROLES[user.role],
        "organization_id": user.organization_id, "organization": org and org.name,
        "department_id": user.department_id, "department": dept and dept.name,
        "can_edit": user.role != "viewer", "can_email": user.role != "viewer",
        "is_admin": user.role in ("super_admin", "org_admin"), "masked": is_masked(user),
    }


@router.post("/login")
def login(
    data: LoginIn, request: Request, response: Response, db: DB,
    x_requested_with: Annotated[str | None, Header()] = None,
    x_real_ip: Annotated[str | None, Header()] = None,
):
    if x_requested_with != "portal":
        raise HTTPException(403, "Missing X-Requested-With header")
    email = data.email.strip().lower()
    key = f"{email}|{x_real_ip or (request.client.host if request.client else '-')}"
    if too_many_failures(db, key):
        raise HTTPException(
            429, f"Too many failed attempts. Try again in {get_settings().login_window_minutes} minutes.")
    user = db.scalar(select(User).where(func.lower(User.email) == email, User.is_active))
    if not verify_password(user.password_hash if user else None, data.password):
        record_failure(db, key)
        db.commit()
        raise HTTPException(401, "Wrong e-mail or password")
    clear_failures(db, key)
    token = create_session(db, user)
    audit.record(db, user, "login", "user", user.id)
    db.commit()
    settings = get_settings()
    response.set_cookie(
        COOKIE_NAME, token, max_age=settings.session_hours * 3600, httponly=True,
        secure=settings.cookie_secure, samesite="strict", path="/api")
    return user_out(db, user)


@router.post("/logout", status_code=204)
def logout(
    response: Response, db: DB, user: CurrentUser,
    portal_session: Annotated[str | None, Cookie()] = None,
):
    end_session(db, portal_session)
    audit.record(db, user, "logout", "user", user.id)
    db.commit()
    response.delete_cookie(COOKIE_NAME, path="/api")


@router.get("/me")
def me(db: DB, user: CurrentUser):
    return user_out(db, user)


@router.get("/demo-accounts")
def demo_accounts(db: DB):
    """E-mail and role only, and only while DEMO_MODE is on. Never passwords."""
    if not get_settings().demo_mode:
        return []
    return [
        {"email": u.email, "role": ROLES[u.role]}
        for u in db.scalars(select(User).where(User.is_active).order_by(User.id).limit(10))
    ]
