from typing import Annotated

from fastapi import Cookie, Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from .db import get_db
from .models import User
from .security import session_user

COOKIE_NAME = "portal_session"
DB = Annotated[Session, Depends(get_db)]


def current_user(
    request: Request,
    db: DB,
    portal_session: Annotated[str | None, Cookie()] = None,
    x_requested_with: Annotated[str | None, Header()] = None,
) -> User:
    # A cross-site form cannot set this header, so together with the
    # SameSite=Strict cookie it blocks cross-site request forgery.
    if request.method not in ("GET", "HEAD") and x_requested_with != "portal":
        raise HTTPException(403, "Missing X-Requested-With header")
    user = session_user(db, portal_session) if portal_session else None
    if user is None:
        raise HTTPException(401, "Please sign in")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def require_roles(*roles: str):
    def check(user: CurrentUser) -> User:
        if user.role not in roles:
            raise HTTPException(403, "Your role does not allow this action")
        return user

    return check


Editor = Annotated[User, Depends(require_roles("super_admin", "org_admin", "dept_staff"))]
Admin = Annotated[User, Depends(require_roles("super_admin", "org_admin"))]
