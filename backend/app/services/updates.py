"""Email and WhatsApp updates: who gets them, and how people turn them on and off.

Notifications always appear in the app (`notifications.notify`). An `UpdateChannel` row says where
else one person wants them, and `app.jobs.deliver` sends them there. An email address first has to
be confirmed with a link, and a WhatsApp number is linked by sending us a code from it, so nobody
can sign up someone else's address or phone.
"""

import re
import secrets
import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.config import get_settings
from app.core.errors import AppError, conflict
from app.core.security import create_link_token, hmac_hash, read_link_token, sha256_hex
from app.models import UpdateChannel, User
from app.models.enums import ChannelKind
from app.schemas.updates import UpdatesOut
from app.services import audit, mailer, whatsapp

CONFIRM_EMAIL, UNSUBSCRIBE = "confirm_email", "unsubscribe"  # what a signed link may be used for
CONFIRM_LINK_LIFETIME = timedelta(days=3)

CODE_LIFETIME = timedelta(minutes=30)
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I/L
CODE_RE = re.compile(rf"\b([{CODE_ALPHABET}]{{4}})-([{CODE_ALPHABET}]{{4}})\b")
STOP_WORDS, START_WORDS = frozenset({"stop", "unsubscribe"}), frozenset({"start"})


def site_url(path: str = "") -> str:
    return get_settings().public_base_url.rstrip("/") + path


def _channel(
    db: Session, user_id: uuid.UUID, kind: ChannelKind, *, lock: bool = False
) -> UpdateChannel | None:
    stmt = select(UpdateChannel).where(UpdateChannel.user_id == user_id, UpdateChannel.kind == kind)
    return db.scalar(stmt.with_for_update() if lock else stmt)


def _record(db: Session, user_id: uuid.UUID, action: str, ip: str | None = None) -> None:
    audit.record(db, actor_id=user_id, action=action, entity_type="user", entity_id=user_id, ip=ip)


def _masked(address: str | None) -> str | None:
    """+919876543210 → "•••• 3210": enough for its owner to recognise."""
    return f"•••• {address[-4:]}" if address else None


def overview(db: Session, user: User) -> UpdatesOut:
    rows = db.scalars(select(UpdateChannel).where(UpdateChannel.user_id == user.id))
    channels = {c.kind: c for c in rows}
    email, wa = channels.get(ChannelKind.email), channels.get(ChannelKind.whatsapp)
    return UpdatesOut(
        email_available=mailer.enabled(),
        email_confirmed=user.email_verified_at is not None,
        email_on=bool(email and email.enabled),
        whatsapp_available=whatsapp.enabled(),
        whatsapp_number=_masked(wa.address) if wa else None,
        whatsapp_on=bool(wa and wa.address and wa.enabled),
    )


def _switch(channel: UpdateChannel, on: bool) -> None:
    if on and not channel.enabled:
        channel.sent_until = clock.now()  # what came in meanwhile isn't sent late
        channel.failures, channel.retry_at, channel.last_error = 0, None, None
    channel.enabled = on


def set_switches(
    db: Session, user: User, *, email_on: bool | None, whatsapp_on: bool | None, ip: str | None
) -> None:
    for kind, on in ((ChannelKind.email, email_on), (ChannelKind.whatsapp, whatsapp_on)):
        if on is None:
            continue
        channel = _channel(db, user.id, kind, lock=True)
        if channel is None or (kind == ChannelKind.whatsapp and channel.address is None):
            first = "Confirm your email" if kind == ChannelKind.email else "Connect your WhatsApp"
            raise conflict(f"{first} first.", code="not_connected")
        _switch(channel, on)
        _record(db, user.id, f"updates.{kind.value}_{'on' if on else 'off'}", ip)


# Email -------------------------------------------------------------------------------------


def _email_subject(user: User) -> str:
    """Ties a confirmation link to one address, in case the account's address ever changes."""
    return f"{user.id}:{sha256_hex(user.email)[:16]}"


def _user_from(db: Session, subject: str | None) -> User | None:
    try:
        return db.get(User, uuid.UUID((subject or "").partition(":")[0]))
    except ValueError:
        return None


def confirmation_email(user: User) -> mailer.Email:
    token = create_link_token(CONFIRM_EMAIL, _email_subject(user), CONFIRM_LINK_LIFETIME)
    return mailer.Email(
        to=user.email,
        subject="Confirm your email for NextBanyan",
        heading="Confirm your email",
        intro="Press the button and we'll email you about offers, approvals and payments on your "
        f"NextBanyan account. The link works for {CONFIRM_LINK_LIFETIME.days} days.",
        # After a #, so the token never reaches a server log.
        button=("Confirm my email", site_url(f"/confirm-email#token={token}")),
        footer="Didn't sign up for NextBanyan? Ignore this email and you won't hear from us.",
    )


def confirm_email(db: Session, token: str) -> None:
    subject = read_link_token(token, CONFIRM_EMAIL)
    user = _user_from(db, subject)
    if user is None or not user.is_active or subject != _email_subject(user):
        raise AppError(
            400,
            "invalid_token",
            "This link is invalid or has expired. Log in and ask for a new one on your account "
            "page.",
        )
    if user.email_verified_at is not None:
        return
    user.email_verified_at = clock.now()
    db.add(UpdateChannel(user_id=user.id, kind=ChannelKind.email))
    _record(db, user.id, "updates.email_confirmed")


def unsubscribe_token(user: User) -> str:
    return create_link_token(UNSUBSCRIBE, str(user.id))


def unsubscribe(db: Session, token: str) -> None:
    """From the link in an email, so it works without logging in. Repeating it changes nothing."""
    user = _user_from(db, read_link_token(token, UNSUBSCRIBE))
    if user is None:
        raise AppError(400, "invalid_token", "This link is invalid. Log in to turn emails off.")
    channel = _channel(db, user.id, ChannelKind.email, lock=True)
    if channel is not None and channel.enabled:
        _switch(channel, False)
        _record(db, user.id, "updates.email_off")


# WhatsApp ----------------------------------------------------------------------------------


def _code_hash(code: str) -> str:
    return hmac_hash(code.replace("-", ""), "whatsapp-code")


def start_whatsapp(db: Session, user: User) -> str:
    """A link that opens WhatsApp with our code in it. Sending that message links the number."""
    if not whatsapp.enabled():
        raise AppError(409, "whatsapp_off", "WhatsApp updates aren't available yet.")
    channel = _channel(db, user.id, ChannelKind.whatsapp, lock=True)
    if channel is None:
        channel = UpdateChannel(user_id=user.id, kind=ChannelKind.whatsapp, enabled=False)
        db.add(channel)
    raw = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
    code = f"{raw[:4]}-{raw[4:]}"
    channel.link_code_hash = _code_hash(code)
    channel.link_code_expires_at = clock.now() + CODE_LIFETIME
    return whatsapp.chat_link(f"Send me NextBanyan updates here. My code: {code}")


def disconnect_whatsapp(db: Session, user: User, ip: str | None) -> None:
    channel = _channel(db, user.id, ChannelKind.whatsapp, lock=True)
    if channel is not None:
        db.delete(channel)
        _record(db, user.id, "updates.whatsapp_disconnected", ip)


def handle_whatsapp(db: Session, message: whatsapp.Incoming) -> str | None:
    """Someone wrote to our number: a code links it, STOP and START switch it. Returns our reply;
    anything else gets none, so two bots can never keep each other talking."""
    word = re.sub(r"\W", "", message.text).lower()
    if word in STOP_WORDS | START_WORDS:
        on = word in START_WORDS
        channels = db.scalars(
            select(UpdateChannel)
            .where(
                UpdateChannel.kind == ChannelKind.whatsapp,
                UpdateChannel.address == message.sender,
            )
            .order_by(UpdateChannel.id)
            .with_for_update()
        ).all()
        for channel in channels:
            _switch(channel, on)
            _record(db, channel.user_id, f"updates.whatsapp_{'on' if on else 'off'}")
        if not channels:
            return None
        if on:
            return "NextBanyan updates are on again. Reply STOP to turn them off."
        return "Done: no more NextBanyan updates here. Reply START to turn them back on."

    code = CODE_RE.search(message.text.upper())
    if code is None:
        return None
    channel = db.scalar(
        select(UpdateChannel)
        .where(
            UpdateChannel.link_code_hash == _code_hash(code.group()),
            UpdateChannel.link_code_expires_at > clock.now(),
        )
        .with_for_update()
    )
    if channel is None:
        return (
            "That code has expired. Open your account page and tap “Connect WhatsApp” again: "
            + site_url("/app/account")
        )
    channel.address = message.sender
    channel.link_code_hash = channel.link_code_expires_at = None
    channel.enabled = False
    _switch(channel, True)
    _record(db, channel.user_id, "updates.whatsapp_connected")
    return (
        "Connected. NextBanyan will message you here about offers, approvals and payments. "
        "Reply STOP at any time to turn this off."
    )
