"""Authentication and role guards shared by all routes.

Role checks live here; *ownership* checks (is this my business / my deal?) live in
`app/services/access.py` and are called by each route.
"""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core import acting
from app.core.acting import Acting
from app.core.db import get_db
from app.core.errors import AppError, forbidden
from app.core.security import decode_access_token
from app.models import User
from app.models.enums import Role

ACCESS_COOKIE = "double_access"
REFRESH_COOKIE = "double_refresh"

DbSession = Annotated[Session, Depends(get_db)]


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _session_user(db: Session, claims: dict[str, Any], claim: str) -> User | None:
    """The person a token names, unless they've been disabled or signed out since."""
    try:
        user = db.get(User, uuid.UUID(str(claims[claim])))
    except ValueError:
        return None
    if user is None or not user.is_active:
        return None
    if user.sessions_valid_from and claims.get("iat", 0) < user.sessions_valid_from.timestamp():
        return None
    return user


def get_optional_user(request: Request, db: DbSession) -> User | None:
    token = request.cookies.get(ACCESS_COOKIE)
    claims = decode_access_token(token) if token else None
    if claims is None:
        return None
    user = _session_user(db, claims, "sub")
    if user is not None and "act" in claims:
        admin = _session_user(db, claims, "act")
        if admin is None or admin.role != Role.admin:
            return None
        until = datetime.fromtimestamp(claims["exp"], UTC)
        acting.begin(db, Acting(admin.id, admin.full_name, until))
    return user


def get_current_user(user: User | None = Depends(get_optional_user)) -> User:
    if user is None:
        raise AppError(401, "unauthorized", "Please log in to continue.")
    return user


def require_roles(*roles: Role) -> Callable[[User], User]:
    allowed = frozenset(roles)

    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed:
            raise forbidden("Your account type can't do this.")
        return user

    return dependency


def get_account_holder(db: DbSession, user: User = Depends(get_current_user)) -> User:
    """For what only the person themselves may do: their password, their phone, their logins."""
    if acting.current(db) is not None:
        raise AppError(
            403,
            "not_your_account",
            f"Only {user.full_name} can do this, from their own login.",
        )
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
AccountHolder = Annotated[User, Depends(get_account_holder)]
OptionalUser = Annotated[User | None, Depends(get_optional_user)]
AdminUser = Annotated[User, Depends(require_roles(Role.admin))]
OwnerUser = Annotated[User, Depends(require_roles(Role.business_owner))]
OwnerOrAdmin = Annotated[User, Depends(require_roles(Role.business_owner, Role.admin))]
InfluencerUser = Annotated[User, Depends(require_roles(Role.influencer))]
InfluencerOrAdmin = Annotated[User, Depends(require_roles(Role.influencer, Role.admin))]
Redeemer = Annotated[
    User, Depends(require_roles(Role.business_staff, Role.business_owner, Role.admin))
]
