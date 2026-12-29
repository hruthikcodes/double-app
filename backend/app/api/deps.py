"""Authentication and role guards shared by all routes.

Role checks live here; *ownership* checks (is this my business / my deal?) live in
`app/services/access.py` and are called by each route.
"""

import uuid
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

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


def get_optional_user(request: Request, db: DbSession) -> User | None:
    token = request.cookies.get(ACCESS_COOKIE)
    if not token:
        return None
    claims = decode_access_token(token)
    if claims is None:
        return None
    try:
        user_id = uuid.UUID(str(claims["sub"]))
    except ValueError:
        return None
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        return None
    if user.sessions_valid_from and claims.get("iat", 0) < user.sessions_valid_from.timestamp():
        return None  # from before the password changed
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


CurrentUser = Annotated[User, Depends(get_current_user)]
OptionalUser = Annotated[User | None, Depends(get_optional_user)]
AdminUser = Annotated[User, Depends(require_roles(Role.admin))]
OwnerUser = Annotated[User, Depends(require_roles(Role.business_owner))]
OwnerOrAdmin = Annotated[User, Depends(require_roles(Role.business_owner, Role.admin))]
InfluencerUser = Annotated[User, Depends(require_roles(Role.influencer))]
InfluencerOrAdmin = Annotated[User, Depends(require_roles(Role.influencer, Role.admin))]
Redeemer = Annotated[
    User, Depends(require_roles(Role.business_staff, Role.business_owner, Role.admin))
]
