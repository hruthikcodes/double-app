"""In-app notifications.

Every notification is stored as a row (the in-app channel). Extra delivery channels such as
email (Oracle Email Delivery) can be added later by registering an object with a
`deliver(notification, user)` method in `CHANNELS`; nothing else needs to change.
"""

import uuid
from typing import Protocol

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core import clock
from app.models import Notification, User
from app.models.enums import Role


class NotificationChannel(Protocol):
    def deliver(self, notification: Notification, user: User) -> None: ...


CHANNELS: list[NotificationChannel] = []


def notify(
    db: Session,
    user_id: uuid.UUID,
    type_: str,
    title: str,
    body: str = "",
    link: str | None = None,
) -> Notification:
    n = Notification(user_id=user_id, type=type_, title=title, body=body, link=link)
    db.add(n)
    if CHANNELS:
        user = db.get(User, user_id)
        if user is not None:
            for channel in CHANNELS:
                channel.deliver(n, user)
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
