"""In-app notifications.

Every notification is stored as a row. People who turned on email or WhatsApp updates get the new,
unread ones there too: `app.jobs.deliver` picks them up, so nothing here waits for a mail server.
"""

import uuid

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core import clock
from app.models import Notification, User
from app.models.enums import Role

TITLE_LENGTH = 140  # the column's length; titles often hold a campaign's own title


def notify(
    db: Session,
    user_id: uuid.UUID,
    type_: str,
    title: str,
    body: str = "",
    link: str | None = None,
) -> Notification:
    if len(title) > TITLE_LENGTH:
        title = title[: TITLE_LENGTH - 1].rstrip() + "…"
    n = Notification(user_id=user_id, type=type_, title=title, body=body, link=link)
    db.add(n)
    return n


def notify_admins(
    db: Session, type_: str, title: str, body: str = "", link: str | None = None
) -> None:
    admin_ids = db.scalars(
        select(User.id).where(User.role == Role.admin, User.is_active.is_(True))
    ).all()
    for admin_id in admin_ids:
        notify(db, admin_id, type_, title, body, link)


def unread_count(db: Session, user_id: uuid.UUID) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.user_id == user_id, Notification.read_at.is_(None))
        )
        or 0
    )


def mark_read(db: Session, user_id: uuid.UUID, ids: list[uuid.UUID] | None) -> int:
    stmt = (
        update(Notification)
        .where(Notification.user_id == user_id, Notification.read_at.is_(None))
        .values(read_at=clock.now())
    )
    if ids is not None:
        stmt = stmt.where(Notification.id.in_(ids))
    result = db.execute(stmt)
    return int(getattr(result, "rowcount", 0) or 0)
