"""Pages connected to Instagram by their owner logging in there.

That proves who runs the page (no code in the bio needed). From then on the follower count, and the
views, reach, shares and likes of Launch Campaign posts, come from Instagram once a day instead of
from what the page types in. The access token is stored encrypted and only allows reading.

People can disconnect here or in their Instagram settings; Meta then tells us (`forget`).
"""

import logging
import secrets
import uuid
from datetime import datetime, timedelta

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import AppError, conflict
from app.core.security import create_link_token, read_link_token, seal, unseal
from app.models import InfluencerProfile, InstagramAccount, LaunchBooking, User
from app.models.enums import BookingStatus, Platform
from app.schemas.influencer import InstagramOut
from app.services import access, audit, instagram, launch_bookings, notifications
from app.services.instagram import InstagramError, Token
from app.services.updates import site_url

log = logging.getLogger("double.instagram")

CONNECTED = InstagramAccount.token.is_not(None)

RETURN_PATH = "/app/instagram"  # also in Meta's dashboard: the only page a login may return to
LOGIN_WITHIN = timedelta(minutes=15)
SYNC_EVERY = timedelta(hours=24)
MAX_PER_RUN = 50
RENEW_WITH_LEFT = timedelta(days=30)
# A post's numbers are read daily from its second day (Meta is up to 48 hours behind) for two weeks.
READ_POST_AFTER = timedelta(hours=24)
READ_POST_FOR = timedelta(days=14)


def connected(db: Session, profile: InfluencerProfile) -> InstagramAccount | None:
    return db.scalar(
        select(InstagramAccount).where(InstagramAccount.influencer_id == profile.id, CONNECTED)
    )


def overview(db: Session, profile: InfluencerProfile) -> InstagramOut:
    row = connected(db, profile)
    return InstagramOut(
        available=instagram.enabled() and profile.platform == Platform.instagram,
        username=row.username if row else None,
        synced_at=row.synced_at if row else None,
        needs_login=row.needs_login if row else False,
    )


def start(db: Session, user: User) -> str:
    """Where to send the person to log in. `state` ties the answer to them."""
    if not instagram.enabled():
        raise conflict("Connecting Instagram isn't switched on yet.", code="instagram_off")
    if access.my_influencer_profile(db, user).platform != Platform.instagram:
        raise conflict("Your page isn't on Instagram.", code="not_instagram")
    state = create_link_token("instagram", str(user.id), LOGIN_WITHIN)
    return instagram.login_url(site_url(RETURN_PATH), state)


def finish(db: Session, user: User, code: str, state: str, ip: str | None) -> InfluencerProfile:
    if read_link_token(state, "instagram") != str(user.id):
        raise AppError(400, "wrong_login", "That login has expired. Please connect again.")
    db.commit()  # nothing to save: gives the database connection back while Instagram answers
    try:
        token = instagram.token_for(code, site_url(RETURN_PATH))
        account = instagram.account(token.value)
    except InstagramError as exc:
        raise AppError(
            502, "instagram_failed", "Instagram didn't finish the login. Please try again."
        ) from exc
    profile = access.my_influencer_profile(db, user, lock=True)
    if account.username != profile.handle:
        raise conflict(
            f"You logged in to Instagram as @{account.username}, but your page here is "
            f"@{profile.handle}. Log in to that account, or change your handle here first.",
            code="other_instagram",
        )
    same_account = InstagramAccount.user_id == account.user_id
    if db.scalar(
        select(InstagramAccount.id).where(
            same_account, CONNECTED, InstagramAccount.influencer_id != profile.id
        )
    ):
        raise conflict(
            "That Instagram account is already connected to another page here.",
            code="instagram_taken",
        )
    before = connected(db, profile)
    if before is not None and before.user_id != account.user_id:
        _let_go(before)  # another account had this name
        db.flush()
    row = db.scalar(
        select(InstagramAccount).where(same_account, InstagramAccount.influencer_id == profile.id)
    ) or InstagramAccount(influencer_id=profile.id)
    now = clock.now()
    _store(profile, row, account, token, now)
    db.add(row)
    proof = {"handle": profile.handle, "by": "Instagram login"}
    _audit(db, profile, "instagram.connected", user, ip, **proof)
    if profile.ownership_verified_at is None:
        profile.ownership_verified_at = now
        _audit(db, profile, "influencer.ownership_verified", user, ip, **proof)
    return profile


def disconnect(db: Session, profile: InfluencerProfile, actor: User, ip: str | None) -> None:
    row = connected(db, profile)
    if row is not None:
        _let_go(row)
        _audit(db, profile, "instagram.disconnected", actor, ip, handle=profile.handle)


def _let_go(row: InstagramAccount) -> None:
    row.token, row.followers, row.needs_login = None, None, False


def forget(db: Session, meta_user_id: str, *, erase: bool) -> str:
    """They removed NextBanyan in their Instagram settings, or (`erase`) asked Meta to have us
    delete their data, now or after removing us. Returns a code they can ask about."""
    reference = secrets.token_hex(5).upper()
    ids = or_(InstagramAccount.user_id == meta_user_id, InstagramAccount.login_id == meta_user_id)
    for found in db.scalars(
        select(InstagramAccount).where(ids).order_by(InstagramAccount.influencer_id)
    ).all():
        profile, row = _lock(db, found)
        if row is None or (row.token is None and not erase):
            continue
        if erase:
            launch_bookings.erase_instagram_numbers(db, profile.id)
            db.delete(row)
        else:
            _let_go(row)
        action = "instagram.erased" if erase else "instagram.disconnected"
        _audit(db, profile, action, None, None, reference=reference)
        notifications.notify(
            db,
            profile.user_id,
            "instagram_disconnected",
            "Your Instagram data is deleted" if erase else "Instagram is disconnected",
            f"You asked for it at Instagram. Your code for questions: {reference}."
            if erase
            else "You removed NextBanyan in your Instagram settings. You can connect again any "
            "time.",
            "/app/profile",
        )
    return reference


def _audit(
    db: Session,
    profile: InfluencerProfile,
    action: str,
    actor: User | None,
    ip: str | None,
    **data: str,
) -> None:
    audit.record(
        db,
        actor_id=actor.id if actor else None,
        action=action,
        entity_type="influencer_profile",
        entity_id=profile.id,
        data=data,
        ip=ip,
    )


def _store(
    profile: InfluencerProfile,
    row: InstagramAccount,
    account: instagram.Account,
    token: Token,
    now: datetime,
) -> None:
    row.user_id, row.login_id, row.username = account.user_id, account.login_id, account.username
    row.token, row.token_expires_at = seal(token.value), token.expires_at
    row.synced_at, row.tried_at, row.needs_login = now, now, False
    row.followers = account.followers
    if account.followers is not None:
        profile.follower_count = account.followers
        if profile.approved_numbers:  # Instagram's own number needs nobody's approval
            profile.approved_numbers = profile.approved_numbers | {
                "follower_count": account.followers
            }


# ---- once a day ------------------------------------------------------------------------------


def sync_due(db: Session, now: datetime) -> int:
    """Hourly: reads the accounts whose last reading is a day old. Commits after each one."""
    if not instagram.enabled():
        return 0
    due = db.scalars(
        select(InstagramAccount.id)
        .join(InfluencerProfile, InfluencerProfile.id == InstagramAccount.influencer_id)
        .join(User, User.id == InfluencerProfile.user_id)
        .where(
            CONNECTED,
            InstagramAccount.synced_at < now - SYNC_EVERY,
            InstagramAccount.needs_login.is_(False),
            User.is_active,
        )
        .order_by(InstagramAccount.tried_at)
        .limit(MAX_PER_RUN)
    ).all()
    done = 0
    for account_id in due:
        try:
            _sync(db, account_id, now)
            db.commit()
            done += 1
        except InstagramError as exc:
            db.rollback()
            log.warning("Couldn't read Instagram account %s: %s", account_id, exc)
            if exc.down:
                break
            db.execute(
                update(InstagramAccount)
                .where(InstagramAccount.id == account_id)
                .values(tried_at=now)
            )
            db.commit()
    return done


def _sync(db: Session, account_id: uuid.UUID, now: datetime) -> None:
    """Asks Instagram everything first and only then locks and writes, so nobody waits for it."""
    read = db.get(InstagramAccount, account_id)
    if read is None or read.token is None:
        return
    before = read.token
    ended, posts = False, []
    try:
        secret = unseal(before)
        if secret is None:
            raise InstagramError("the token can't be read", expired=True)
        token = Token(secret, read.token_expires_at)
        if token.expires_at - now < RENEW_WITH_LEFT:
            token = instagram.renew(secret)
        account = instagram.account(token.value)
        posts = _read_posts(db, read, token.value, now)
    except InstagramError as exc:
        if exc.down or (not exc.expired and read.token_expires_at > now):
            raise
        ended = True

    profile, row = _lock(db, read)
    if row is None or row.token != before:
        return  # they disconnected or connected anew in the meantime
    if ended:
        _access_ended(db, profile, row)
        return
    renamed = account.username != row.username
    _store(profile, row, account, token, now)
    for booking, media_id, numbers in posts:
        launch_bookings.record_instagram_numbers(db, booking, media_id, numbers, now)
    if renamed and account.username != profile.handle:
        notifications.notify(
            db,
            profile.user_id,
            "instagram_renamed",
            f"You're @{account.username} on Instagram now",
            "Change your handle on your NextBanyan profile too, so brands find the right page.",
            "/app/profile",
        )


def _lock(db: Session, row: InstagramAccount) -> tuple[InfluencerProfile, InstagramAccount | None]:
    """The page, locked, and its connection as it is now. Everyone who changes a connection locks
    the page first, then bookings."""
    profile = access.lock_row(db, db.get_one(InfluencerProfile, row.influencer_id))
    return profile, db.get(InstagramAccount, row.id, populate_existing=True)


def _access_ended(db: Session, profile: InfluencerProfile, row: InstagramAccount) -> None:
    row.needs_login = True
    notifications.notify(
        db,
        profile.user_id,
        "instagram_disconnected",
        "Connect Instagram again",
        "Instagram ended NextBanyan's access. Connect again so your numbers stay up to date.",
        "/app/profile",
    )


def _read_posts(
    db: Session, row: InstagramAccount, token: str, now: datetime
) -> list[tuple[LaunchBooking, str, dict[str, int]]]:
    bookings = db.scalars(
        select(LaunchBooking).where(
            LaunchBooking.influencer_id == row.influencer_id,
            LaunchBooking.status.in_(
                [BookingStatus.published, BookingStatus.verified, BookingStatus.completed]
            ),
            LaunchBooking.published_at < now - READ_POST_AFTER,
            LaunchBooking.published_at > now - READ_POST_FOR,
            # Numbers our team confirmed by hand stay as they are.
            or_(
                LaunchBooking.metrics_confirmed_at.is_(None),
                LaunchBooking.metrics_from_instagram.is_(True),
            ),
        )
    ).all()
    found = []
    for booking in bookings:
        code = instagram.shortcode(booking.post_url or "")
        if code is None:
            continue  # a story, or not on Instagram
        try:
            media_id = booking.instagram_media_id or instagram.find_post(token, row.user_id, code)
            numbers = instagram.post_numbers(token, media_id) if media_id else {}
        except InstagramError as exc:
            if exc.expired or exc.down:
                raise
            log.warning("Couldn't read the post of booking %s: %s", booking.id, exc)
            continue
        if media_id and numbers:
            found.append((booking, media_id, numbers))
    return found
