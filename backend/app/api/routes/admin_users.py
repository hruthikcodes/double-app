"""Admin only: everybody's accounts."""

import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request, Response, status
from sqlalchemy import select

from app.api.deps import AdminUser, DbSession, client_ip
from app.api.routes.auth import set_access_cookie
from app.core.rate_limit import limiter
from app.models import Notification
from app.models.enums import Role
from app.schemas.accounts import (
    AccountCreated,
    AccountIn,
    AccountListItem,
    AccountOut,
    AccountStatus,
    AccountUpdate,
    AnnouncementIn,
    AnnouncementOut,
    ConfirmIn,
    MessageIn,
    PasswordLink,
)
from app.schemas.auth import MeOut
from app.schemas.common import Page, PageParams, page_params, paginate
from app.schemas.notification import NotificationOut
from app.services import accounts as svc
from app.services import auth, mailer

router = APIRouter(prefix="/admin/users", tags=["admin: accounts"])

# What asks for the admin's own password can't be used to guess it.
CONFIRMED = "5/minute;30/hour"


@router.get("", response_model=Page[AccountListItem])
def list_accounts(
    _: AdminUser,
    db: DbSession,
    params: PageParams = Depends(page_params),
    q: Annotated[str | None, Query(max_length=100)] = None,
    role: Role | None = None,
    is_active: bool | None = None,
    sort: svc.Sort = "newest",
) -> Page[AccountListItem]:
    items, total = svc.find(db, params, q, role, is_active, sort)
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


@router.post("", response_model=AccountCreated, status_code=status.HTTP_201_CREATED)
@limiter.limit(CONFIRMED)
def create_account(
    request: Request, body: AccountIn, admin: AdminUser, db: DbSession
) -> AccountCreated:
    user, password = svc.create(db, admin, body, client_ip(request))
    db.commit()
    return AccountCreated(account=svc.account_out(db, user, admin), temporary_password=password)


@router.post("/messages", response_model=AnnouncementOut)
@limiter.limit(CONFIRMED)
def message_everyone(
    request: Request, body: AnnouncementIn, admin: AdminUser, db: DbSession
) -> AnnouncementOut:
    people = svc.message_everyone(db, admin, body, client_ip(request))
    db.commit()
    return AnnouncementOut(people=people)


@router.get("/{user_id}", response_model=AccountOut)
def get_account(user_id: uuid.UUID, admin: AdminUser, db: DbSession) -> AccountOut:
    return svc.account_out(db, svc.get(db, user_id), admin)


@router.get("/{user_id}/notifications", response_model=Page[NotificationOut])
def list_notifications(
    user_id: uuid.UUID, _: AdminUser, db: DbSession, params: PageParams = Depends(page_params)
) -> Page[NotificationOut]:
    """What NextBanyan told this person, and whether they read it."""
    stmt = (
        select(Notification)
        .where(Notification.user_id == svc.get(db, user_id).id)
        .order_by(Notification.created_at.desc())
    )
    rows, total = paginate(db, stmt, params)
    return Page(
        items=[NotificationOut.model_validate(n) for n in rows],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


@router.patch("/{user_id}", response_model=AccountOut)
@limiter.limit(CONFIRMED)
def update_account(
    request: Request,
    user_id: uuid.UUID,
    body: AccountUpdate,
    admin: AdminUser,
    db: DbSession,
    background: BackgroundTasks,
) -> AccountOut:
    user = svc.get(db, user_id)
    email = svc.update_details(db, admin, user, body, client_ip(request))
    db.commit()
    if email is not None:
        background.add_task(mailer.send_quietly, email)
    return svc.account_out(db, user, admin)


@router.post("/{user_id}/status", response_model=AccountOut)
def set_status(
    user_id: uuid.UUID, body: AccountStatus, request: Request, admin: AdminUser, db: DbSession
) -> AccountOut:
    user = svc.get(db, user_id)
    svc.set_active(db, admin, user, body.is_active, body.reason, client_ip(request))
    db.commit()
    return svc.account_out(db, user, admin)


@router.post("/{user_id}/sign-out", response_model=AccountOut)
def sign_out(user_id: uuid.UUID, request: Request, admin: AdminUser, db: DbSession) -> AccountOut:
    user = svc.get(db, user_id)
    svc.sign_out(db, admin, user, client_ip(request))
    db.commit()
    return svc.account_out(db, user, admin)


@router.post("/{user_id}/password-link", response_model=PasswordLink)
@limiter.limit(CONFIRMED)
def password_link(
    request: Request,
    response: Response,
    user_id: uuid.UUID,
    body: ConfirmIn,
    admin: AdminUser,
    db: DbSession,
) -> PasswordLink:
    link = svc.password_link(
        db, admin, svc.get(db, user_id), body.your_password, client_ip(request)
    )
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return link


@router.post("/{user_id}/message", status_code=status.HTTP_204_NO_CONTENT)
def send_message(
    user_id: uuid.UUID, body: MessageIn, request: Request, admin: AdminUser, db: DbSession
) -> Response:
    svc.send_message(db, admin, svc.get(db, user_id), body.title, body.body, client_ip(request))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{user_id}/open", response_model=MeOut)
@limiter.limit("20/minute")
def open_account(
    request: Request, response: Response, user_id: uuid.UUID, admin: AdminUser, db: DbSession
) -> MeOut:
    """From here on this browser uses the person's account, for an hour at most. `POST
    /auth/refresh` goes back to the admin's own."""
    user = svc.get(db, user_id)
    token = svc.open_account(db, admin, user, client_ip(request))
    db.commit()
    set_access_cookie(response, token, int(svc.OPEN_FOR.total_seconds()))
    return auth.build_me(db, user)


@router.post("/{user_id}/delete", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit(CONFIRMED)
def delete_account(
    request: Request, user_id: uuid.UUID, body: ConfirmIn, admin: AdminUser, db: DbSession
) -> Response:
    svc.delete_account(db, admin, svc.get(db, user_id), body.your_password, client_ip(request))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
