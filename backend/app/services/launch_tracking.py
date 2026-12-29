"""Tracking links for Launch Campaign posts: count valid clicks, flag suspicious ones.

Every accepted booking gets a link `PUBLIC_BASE_URL/r/<code>` that redirects to the brand's page
with UTM tags, so the brand can match bookings in its own analytics.

A click counts (is *valid*) when:
- the post is live (published, verified or completed) and the campaign isn't cancelled;
- it isn't from a bot or link-preview fetcher;
- the same visitor hasn't clicked this page's link in the last 24 hours. A visitor is the
  first-party cookie NextBanyan sets on the redirect; without it, the IP + browser pair. The cookie
  matters in India, where mobile networks put thousands of people behind one IP address;
- the same IP isn't hammering the link (more than 20 clicks a minute).
Only keyed hashes of the cookie, IP and user agent are stored.

`click_flags` spots patterns that need a human look before a bonus is paid.
"""

import re
import secrets
import uuid
from collections import Counter
from datetime import datetime, timedelta
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.config import get_settings
from app.core.security import hmac_hash
from app.core.validators import slugify
from app.models import LaunchBooking, LaunchClick
from app.models.enums import BookingStatus, LaunchStatus
from app.services.codes import ALPHABET

VISITOR_COOKIE = "dbl_vid"
TRACKING_CODE_LENGTH = 8
DEDUPE_WINDOW = timedelta(hours=24)
BURST_PER_MINUTE = 20
KEPT_INVALID_PER_HOUR = 100  # from one IP on one link, so a flood can't fill the disk
LIVE_STATUSES = (BookingStatus.published, BookingStatus.verified, BookingStatus.completed)
BOT_UA = re.compile(
    r"bot|crawl|spider|slurp|preview|facebookexternalhit|whatsapp|telegram|discord|slack"
    r"|twitter|linkedin|embedly|curl|wget|python|httpclient|headless|okhttp|axios|go-http|java/",
    re.IGNORECASE,
)

# click_flags thresholds
FLAG_MIN_CLICKS = 20
SINGLE_SOURCE_SHARE = 0.2  # one IP behind more than 20% of valid clicks
BURST_MIN_CLICKS = 40
BURST_MINUTE_SHARE = 0.25  # a single minute holding more than 25% of valid clicks


def new_tracking_code(db: Session) -> str:
    while True:
        code = "".join(secrets.choice(ALPHABET) for _ in range(TRACKING_CODE_LENGTH))
        if db.scalar(select(LaunchBooking.id).where(LaunchBooking.tracking_code == code)) is None:
            return code


def tracking_url(booking: LaunchBooking) -> str | None:
    if not booking.tracking_code:
        return None
    return f"{get_settings().public_base_url.rstrip('/')}/r/{booking.tracking_code}"


def booking_for_code(db: Session, code: str) -> LaunchBooking | None:
    clean = re.sub(r"[^A-Za-z0-9]", "", code or "").upper()
    if len(clean) != TRACKING_CODE_LENGTH:
        return None
    return db.scalar(select(LaunchBooking).where(LaunchBooking.tracking_code == clean))


def destination(booking: LaunchBooking) -> str:
    """The brand's link with UTM tags added (tags the brand already set are kept)."""
    campaign = booking.campaign
    base = campaign.destination_url or get_settings().public_base_url
    parts = urlsplit(base)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    tags = {
        "utm_source": "nextbanyan",
        "utm_medium": "social",
        "utm_campaign": slugify(campaign.title, 60),
        "utm_content": booking.influencer.handle,
    }
    for key, value in tags.items():
        query.setdefault(key, value)
    return urlunsplit(parts._replace(query=urlencode(query)))


def new_visitor_id() -> str:
    return secrets.token_urlsafe(16)


def record_click(
    db: Session,
    booking: LaunchBooking,
    *,
    ip: str | None,
    user_agent: str | None,
    visitor_id: str | None,
) -> LaunchClick | None:
    """The stored click, or None when this address already has plenty of clicks that don't count."""
    now = clock.now()
    ip_h = hmac_hash(ip, "launch_ip") if ip else None
    ua_h = hmac_hash(user_agent, "launch_ua") if user_agent else None
    vis_h = hmac_hash(visitor_id, "launch_visitor") if visitor_id else None

    reason: str | None = None
    if booking.status not in LIVE_STATUSES or booking.campaign.status == LaunchStatus.cancelled:
        reason = "not_live"
    elif not user_agent or BOT_UA.search(user_agent):
        reason = "bot"
    else:
        same_visitor = (
            LaunchClick.visitor_hash == vis_h
            if vis_h
            else and_(LaunchClick.ip_hash == ip_h, LaunchClick.ua_hash == ua_h)
        )
        duplicate = db.scalar(
            select(LaunchClick.id)
            .where(
                LaunchClick.booking_id == booking.id,
                LaunchClick.valid.is_(True),
                LaunchClick.created_at >= now - DEDUPE_WINDOW,
                same_visitor,
            )
            .limit(1)
        )
        if duplicate is not None:
            reason = "duplicate"
        elif ip_h is not None:
            recent = db.scalar(
                select(func.count())
                .select_from(LaunchClick)
                .where(
                    LaunchClick.booking_id == booking.id,
                    LaunchClick.ip_hash == ip_h,
                    LaunchClick.created_at >= now - timedelta(minutes=1),
                )
            )
            if (recent or 0) >= BURST_PER_MINUTE:
                reason = "burst"
    if reason is not None:
        kept = db.scalar(
            select(func.count())
            .select_from(LaunchClick)
            .where(
                LaunchClick.booking_id == booking.id,
                LaunchClick.ip_hash == ip_h,
                LaunchClick.valid.is_(False),
                LaunchClick.created_at >= now - timedelta(hours=1),
            )
        )
        if (kept or 0) >= KEPT_INVALID_PER_HOUR:
            return None
    click = LaunchClick(
        booking_id=booking.id,
        valid=reason is None,
        reason=reason,
        visitor_hash=vis_h,
        ip_hash=ip_h,
        ua_hash=ua_h,
    )
    db.add(click)
    return click


def valid_click_counts(db: Session, booking_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not booking_ids:
        return {}
    rows = db.execute(
        select(LaunchClick.booking_id, func.count())
        .where(LaunchClick.booking_id.in_(booking_ids), LaunchClick.valid.is_(True))
        .group_by(LaunchClick.booking_id)
    ).all()
    counts = dict.fromkeys(booking_ids, 0)
    counts.update(dict(rows))
    return counts


def valid_clicks_between(
    db: Session, booking: LaunchBooking, start: datetime, end: datetime
) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(LaunchClick)
            .where(
                LaunchClick.booking_id == booking.id,
                LaunchClick.valid.is_(True),
                LaunchClick.created_at >= start,
                LaunchClick.created_at < end,
            )
        )
        or 0
    )


def click_flags(db: Session, booking: LaunchBooking, start: datetime, end: datetime) -> list[str]:
    """Reasons a booking's clicks need a human look before a bonus is paid."""
    rows = db.execute(
        select(
            LaunchClick.valid, LaunchClick.reason, LaunchClick.ip_hash, LaunchClick.created_at
        ).where(
            LaunchClick.booking_id == booking.id,
            LaunchClick.created_at >= start,
            LaunchClick.created_at < end,
            or_(LaunchClick.valid.is_(True), LaunchClick.reason == "bot"),
        )
    ).all()
    valid = [r for r in rows if r.valid]
    bots = sum(1 for r in rows if r.reason == "bot")
    flags: list[str] = []
    if len(valid) >= FLAG_MIN_CLICKS:
        by_ip = Counter(r.ip_hash for r in valid if r.ip_hash)
        if by_ip and by_ip.most_common(1)[0][1] > SINGLE_SOURCE_SHARE * len(valid):
            flags.append("single_source")
    if bots >= FLAG_MIN_CLICKS and bots > len(valid):
        flags.append("bot_heavy")
    if len(valid) >= BURST_MIN_CLICKS:
        by_minute = Counter(r.created_at.replace(second=0, microsecond=0) for r in valid)
        if by_minute.most_common(1)[0][1] > BURST_MINUTE_SHARE * len(valid):
            flags.append("click_burst")
    return flags
