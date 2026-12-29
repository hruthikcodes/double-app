from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession
from app.core import acting
from app.models import Notification
from app.schemas.common import Page, PageParams, page_params, paginate
from app.schemas.notification import MarkReadIn, NotificationOut, UnreadCount
from app.services import notifications as svc

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=Page[NotificationOut])
def list_notifications(
    user: CurrentUser,
    db: DbSession,
    params: PageParams = Depends(page_params),
    unread_only: bool = False,
) -> Page[NotificationOut]:
    stmt = (
        select(Notification)
        .where(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc())
    )
    if unread_only:
        stmt = stmt.where(Notification.read_at.is_(None))
    rows, total = paginate(db, stmt, params)
    return Page(
        items=[NotificationOut.model_validate(n) for n in rows],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


@router.get("/unread-count", response_model=UnreadCount)
def unread_count(user: CurrentUser, db: DbSession) -> UnreadCount:
    return UnreadCount(count=svc.unread_count(db, user.id))


@router.post("/read", response_model=UnreadCount)
def mark_read(body: MarkReadIn, user: CurrentUser, db: DbSession) -> UnreadCount:
    if acting.current(db) is None:  # an admin looking around leaves their news unread
        svc.mark_read(db, user.id, body.ids)
        db.commit()
    return UnreadCount(count=svc.unread_count(db, user.id))
