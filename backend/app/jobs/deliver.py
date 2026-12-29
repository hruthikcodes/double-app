"""Sends new notifications by email and WhatsApp (`services/updates.py` says who wants them).

Runs inside the API once a minute, and only when email or WhatsApp is set up. Each person gets one
message with everything new since the last one, without what they've already read in the app.
"""

import logging
import re
import threading
import uuid
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.db import session_factory
from app.core.errors import DeliveryError
from app.models import Notification, UpdateChannel, User
from app.models.enums import ChannelKind
from app.services import mailer, updates, whatsapp

log = logging.getLogger("double.jobs.deliver")

INTERVAL_SECONDS = 60
# Not sent for the first 45 seconds: a burst becomes one message, and a slow transaction can't add
# a notification behind `sent_until`.
SETTLE = timedelta(seconds=45)
MAX_AGE = timedelta(days=1)  # older news isn't worth a message
MIN_GAP = {
    ChannelKind.email: timedelta(minutes=10),
    ChannelKind.whatsapp: timedelta(minutes=30),
}
MAX_RETRY_WAIT = timedelta(hours=12)
# People per run, longest waiting first. Mail services limit the pace (Oracle's default is 10 a
# minute) and distrust senders who suddenly go faster.
MAX_PER_RUN = {ChannelKind.email: 10, ChannelKind.whatsapp: 40}
MAX_ITEMS = 10

# WhatsApp messages cost money, so only what needs an answer, or is about being paid.
WHATSAPP_TYPES = frozenset(
    {
        "deal_accepted",
        "deal_countered",
        "deal_proposed",
        "invoice_issued",
        "launch_approved",
        "launch_bonus",
        "launch_cancelled",
        "launch_changes",
        "launch_design_ready",
        "launch_dispute",
        "launch_dispute_resolved",
        "launch_draft",
        "launch_offer",
        "launch_paid",
        "launch_window_open",
        "payment_recorded",
        "verification_approved",
        "verification_rejected",
    }
)

# Titles and messages can hold other people's words. A web address among them isn't passed on under
# our name; the full text is in the app.
LINK_RE = re.compile(r"\b(?:https?://|www\.)\S+", re.IGNORECASE)

# What went wrong last, for the admin's Connections card. Empty when the service answers.
problems: dict[ChannelKind, str] = {}


def _plain(text: str) -> str:
    return LINK_RE.sub("[link: see it in the app]", text)


def _send_email(user: User, _channel: UpdateChannel, news: Sequence[Notification]) -> None:
    latest = news[-1]
    several = len(news) > 1
    title = f"{len(news)} updates from NextBanyan" if several else _plain(latest.title)
    items = [
        mailer.Item(_plain(n.title), _plain(n.body), updates.site_url(n.link) if n.link else None)
        for n in reversed(news[-MAX_ITEMS:])
    ]
    token = updates.unsubscribe_token(user)
    path = "/app/notifications" if several or not latest.link else latest.link
    mailer.send(
        mailer.Email(
            to=user.email,
            subject=title,
            heading=title,
            intro="" if several else _plain(latest.body),
            items=tuple(items) if several else (),
            button=("Open NextBanyan", updates.site_url(path)),
            footer="You get these because email updates are on for your NextBanyan account.",
            footer_link=("Turn them off", updates.site_url(f"/unsubscribe#token={token}")),
            unsubscribe_url=updates.site_url(f"/api/v1/public/unsubscribe?token={token}"),
        )
    )


def _send_whatsapp(user: User, channel: UpdateChannel, news: Sequence[Notification]) -> None:
    latest = news[-1]
    text, path = _plain(latest.title), latest.link or "/app/notifications"
    if len(news) > 1:
        text, path = f"{len(news)} updates, the latest: {text}", "/app/notifications"
    assert channel.address is not None
    whatsapp.send_update(channel.address, user.full_name.split()[0], text, path)


SENDERS = {ChannelKind.email: _send_email, ChannelKind.whatsapp: _send_whatsapp}
SERVICES = {ChannelKind.email: mailer.enabled, ChannelKind.whatsapp: whatsapp.enabled}


def _news(kind: ChannelKind, now: datetime) -> Select[tuple[Notification]]:
    """Unread, new since the last message, and not too old; joined to its channel."""
    stmt = (
        select(Notification)
        .join(UpdateChannel, UpdateChannel.user_id == Notification.user_id)
        .where(
            UpdateChannel.kind == kind,
            Notification.read_at.is_(None),
            Notification.created_at > func.greatest(UpdateChannel.sent_until, now - MAX_AGE),
            Notification.created_at <= now - SETTLE,
        )
    )
    if kind == ChannelKind.whatsapp:
        stmt = stmt.where(Notification.type.in_(WHATSAPP_TYPES))
    return stmt


def _waiting(db: Session, kind: ChannelKind, now: datetime) -> Sequence[uuid.UUID]:
    stmt = (
        _news(kind, now)
        .with_only_columns(UpdateChannel.id)
        .join(User, User.id == UpdateChannel.user_id)
        .where(
            User.is_active.is_(True),
            UpdateChannel.enabled.is_(True),
            or_(UpdateChannel.retry_at.is_(None), UpdateChannel.retry_at <= now),
            or_(
                UpdateChannel.last_sent_at.is_(None),
                UpdateChannel.last_sent_at <= now - MIN_GAP[kind],
            ),
        )
        .group_by(UpdateChannel.id)
        .order_by(func.min(Notification.created_at))
        .limit(MAX_PER_RUN[kind])
    )
    return db.scalars(stmt).all()


def _deliver(db: Session, channel_id: uuid.UUID, now: datetime) -> bool:
    """Send one person's news. The row stays locked meanwhile, so nothing is sent twice."""
    channel = db.scalar(
        select(UpdateChannel)
        .where(UpdateChannel.id == channel_id, UpdateChannel.enabled.is_(True))
        .with_for_update(skip_locked=True)
    )
    user = db.get(User, channel.user_id) if channel else None
    if channel is None or user is None:
        return False
    news = db.scalars(
        _news(channel.kind, now)
        .where(UpdateChannel.id == channel.id)
        .order_by(Notification.created_at)
    ).all()
    if not news:
        return False
    try:
        SENDERS[channel.kind](user, channel, news)
    except DeliveryError as exc:
        if exc.everyone:
            raise
        channel.failures += 1
        wait = min(timedelta(minutes=2 ** min(channel.failures, 12)), MAX_RETRY_WAIT)
        channel.retry_at = now + wait
        channel.last_error = str(exc)[:300]
        log.warning("%s to user %s failed: %s", channel.kind.value, user.id, exc)
        return False
    channel.sent_until = now - SETTLE
    channel.last_sent_at = now
    channel.failures, channel.retry_at, channel.last_error = 0, None, None
    return True


def run_once() -> int:
    """Send everything that's waiting. Returns how many messages went out."""
    sent = 0
    for kind, available in SERVICES.items():
        if not available():
            continue
        with session_factory()() as db:
            now = clock.now()
            waiting = _waiting(db, kind, now)
            db.commit()
            for channel_id in waiting:
                try:
                    delivered = _deliver(db, channel_id, now)
                    db.commit()
                except DeliveryError as exc:  # the service is down: everyone waits a minute
                    db.rollback()
                    problems[kind] = str(exc)
                    log.error("%s isn't working: %s", kind.value, exc)
                    break
                if delivered:
                    sent += 1
                    problems.pop(kind, None)
    return sent


def start() -> Callable[[], None] | None:
    """Start the background thread. Returns how to stop it, or None when nothing is set up."""
    if not any(available() for available in SERVICES.values()):
        return None
    stopping = threading.Event()

    def loop() -> None:
        while not stopping.wait(INTERVAL_SECONDS):
            try:
                run_once()
            except Exception:
                log.exception("Sending updates failed; trying again in a minute")

    thread = threading.Thread(target=loop, name="updates", daemon=True)
    thread.start()

    def stop() -> None:
        stopping.set()
        thread.join(timeout=8)

    return stop
