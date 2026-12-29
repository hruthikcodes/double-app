"""Accounts, sessions (access JWT + rotating refresh tokens) and password resets."""

import logging
import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import acting, clock, devices, passwords
from app.core.config import get_settings
from app.core.errors import AppError, conflict
from app.core.security import (
    create_access_token,
    create_link_token,
    hash_password,
    needs_rehash,
    new_opaque_token,
    read_link_token,
    sha256_hex,
    verify_password,
)
from app.models import (
    Branch,
    BranchStaff,
    Business,
    InfluencerProfile,
    PasswordResetToken,
    RefreshToken,
    User,
)
from app.models.enums import Role
from app.schemas.auth import (
    BusinessBrief,
    InfluencerBrief,
    MeOut,
    OpenedBy,
    SignupIn,
    StaffBranchBrief,
    UserOut,
)
from app.services import audit, mailer, notifications, updates

logger = logging.getLogger("double.auth")

# A rotated refresh token presented again within this window is treated as a benign race
# (two tabs refreshing at once) rather than token theft.
REFRESH_REUSE_GRACE = timedelta(seconds=20)
RESET_EMAILS_PER_HOUR = 3  # so nobody can flood someone else's inbox
# Wrong passwords in a row before an account's logins pause: 1 minute, then 2, 4… up to 15. This
# stops guessing from many addresses at once, which limits per address can't. Devices that logged in
# to the account before skip the pause, so nobody can lock the owner out by guessing on purpose.
FREE_ATTEMPTS = 10
KNOWN_DEVICE_FOR = timedelta(days=365)
MAX_PAUSE = timedelta(minutes=15)
KEEP_EXPIRED = timedelta(days=7)


def _unauthorized(message: str = "Your session has expired. Please log in again.") -> AppError:
    return AppError(401, "unauthorized", message)


def create_user(
    db: Session,
    *,
    email: str,
    password: str,
    full_name: str,
    role: Role,
    phone: str | None = None,
) -> User:
    email = email.strip().lower()
    passwords.check(password, email=email, full_name=full_name)
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise conflict("An account with this email already exists.", code="email_taken")
    user = User(
        email=email,
        password_hash=hash_password(password),
        full_name=full_name.strip(),
        role=role,
        phone=phone,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise conflict("An account with this email already exists.", code="email_taken") from exc
    return user


def _record(
    db: Session, user: User, action: str, ip: str | None, *, by: User | None, **data: Any
) -> None:
    """`by` is None when we can't tell who it was."""
    audit.record(
        db,
        actor_id=by.id if by else None,
        action=f"user.{action}",
        entity_type="user",
        entity_id=user.id,
        data=data,
        ip=ip,
    )


def signup(db: Session, data: SignupIn, ip: str | None = None) -> User:
    user = create_user(
        db,
        email=data.email,
        password=data.password,
        full_name=data.full_name,
        role=Role(data.role),
        phone=data.phone,
    )
    _record(db, user, "signed_up", ip, by=user, role=user.role)
    return user


def update_account(
    db: Session, user: User, values: dict[str, str | None], actor: User, ip: str | None
) -> User:
    """`values`: the full_name and phone to set, when they're in there."""
    before = {field: getattr(user, field) for field in values}
    for field, value in values.items():
        setattr(user, field, value)
    if changed := audit.changes(before, values):
        _record(db, user, "updated", ip, by=actor, **changed)
    return user


def _lock_user(db: Session, user_id: uuid.UUID) -> User | None:
    """Logging in, refreshing a session and changing the password take turns per account, so a
    session can't slip through while the password changes."""
    db.flush()  # reading the row again would drop changes that aren't written yet
    return db.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    )


def _wrong_password(db: Session, user: User, ip: str | None) -> None:
    user.failed_logins += 1
    over = user.failed_logins - FREE_ATTEMPTS
    if over >= 0:
        pause = min(timedelta(minutes=2 ** min(over, 10)), MAX_PAUSE)
        user.login_paused_until = clock.now() + pause
        logger.warning("Logins for user %s paused after repeated wrong passwords", user.id)
        _record(db, user, "logins_paused", ip, by=None, wrong_passwords=user.failed_logins)
    db.commit()


def device_token(user: User) -> str:
    """Kept in a cookie: "this device has logged in to this account before"."""
    return create_link_token("device", str(user.id), KNOWN_DEVICE_FOR)


def authenticate(
    db: Session,
    email: str,
    password: str,
    device: str | None = None,
    *,
    ip: str | None = None,
    user_agent: str | None = None,
) -> User:
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    checked = user.password_hash if user else None
    db.commit()  # don't hold a database connection while waiting for the password check
    valid = verify_password(checked, password)
    if user is not None:
        user = _lock_user(db, user.id)
    known = bool(user and device and read_link_token(device, "device") == str(user.id))
    paused = user is not None and (user.login_paused_until or clock.now()) > clock.now()
    if paused and not known:
        raise AppError(
            429,
            "too_many_attempts",
            "Too many wrong passwords for this account. Wait a few minutes, or reset your "
            "password.",
        )
    if user is not None and not valid and not known:
        _wrong_password(db, user, ip)
    if user is None or not valid or user.password_hash != checked:
        raise AppError(401, "invalid_credentials", "Email or password is incorrect.")
    user.failed_logins, user.login_paused_until = 0, None
    if not user.is_active:
        raise AppError(
            403, "account_disabled", "This account has been disabled. Contact NextBanyan support."
        )
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    user.last_login_at = clock.now()
    _record(db, user, "logged_in", ip, by=user, device=devices.describe(user_agent))
    return user


def issue_tokens(
    db: Session,
    user: User,
    *,
    family_id: uuid.UUID | None = None,
    user_agent: str | None = None,
) -> tuple[str, str, RefreshToken]:
    """Create an access JWT and a new refresh token row. Returns (access, refresh_raw, row)."""
    access, _ = create_access_token(user.id, user.role.value)
    raw = new_opaque_token()
    row = RefreshToken(
        user_id=user.id,
        family_id=family_id or uuid.uuid4(),
        token_hash=sha256_hex(raw),
        expires_at=clock.now() + timedelta(days=get_settings().refresh_token_days),
        user_agent=(user_agent or "")[:255] or None,
    )
    db.add(row)
    db.flush()
    return access, raw, row


def revoke_family(db: Session, family_id: uuid.UUID) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=clock.now())
    )


def revoke_all_for_user(db: Session, user_id: uuid.UUID) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=clock.now())
    )


def rotate_refresh(db: Session, raw: str, user_agent: str | None) -> tuple[User, str, str]:
    this_token = select(RefreshToken).where(RefreshToken.token_hash == sha256_hex(raw))
    row = db.scalar(this_token)
    if row is None:
        raise _unauthorized()
    _lock_user(db, row.user_id)
    row = db.scalar(this_token.execution_options(populate_existing=True))
    if row is None:
        raise _unauthorized()
    now = clock.now()
    if row.revoked_at is not None:
        still_logged_in = db.scalar(
            select(RefreshToken.id)
            .where(RefreshToken.family_id == row.family_id, RefreshToken.revoked_at.is_(None))
            .limit(1)
        )
        benign_race = (
            row.replaced_by_id is not None
            and now - row.revoked_at < REFRESH_REUSE_GRACE
            and still_logged_in is not None
        )
        if not benign_race:
            logger.warning("Refresh token reuse detected; revoking family %s", row.family_id)
            revoke_family(db, row.family_id)
            db.commit()
            raise _unauthorized()
    if row.expires_at <= now:
        raise _unauthorized()
    user = db.get(User, row.user_id)
    if user is None or not user.is_active:
        raise _unauthorized()
    access, new_raw, new_row = issue_tokens(
        db, user, family_id=row.family_id, user_agent=user_agent
    )
    if row.revoked_at is None:
        row.revoked_at = now
        row.replaced_by_id = new_row.id
    db.commit()
    return user, access, new_raw


def logout(db: Session, raw_refresh: str | None, ip: str | None = None) -> None:
    if not raw_refresh:
        return
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == sha256_hex(raw_refresh)))
    if row is not None:
        user = _lock_user(db, row.user_id)
        revoke_family(db, row.family_id)
        if user is not None and row.revoked_at is None:
            _record(db, user, "logged_out", ip, by=user)
        db.commit()


def sign_out_everywhere(db: Session, user: User) -> None:
    """Every device, at once: tokens handed out up to this second stop working too."""
    _lock_user(db, user.id)
    user.sessions_valid_from = clock.now().replace(microsecond=0) + timedelta(seconds=1)
    revoke_all_for_user(db, user.id)


def set_password(db: Session, user: User, new: str) -> None:
    """Every way of changing a password ends here: all sessions and reset links stop working."""
    passwords.check(new, email=user.email, full_name=user.full_name)
    hashed = hash_password(new)
    _lock_user(db, user.id)
    now = clock.now()
    user.password_hash = hashed
    user.failed_logins, user.login_paused_until = 0, None
    # Whole seconds, like a token's own start time, so the session that continues isn't cut off.
    user.sessions_valid_from = now.replace(microsecond=0)
    revoke_all_for_user(db, user.id)
    db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=now)
    )


def confirm_password(user: User, password: str | None) -> None:
    """For changes that matter too much to trust a phone somebody left unlocked."""
    if not password or not verify_password(user.password_hash, password):
        raise AppError(400, "wrong_password", "Your password is incorrect.")


def change_password(db: Session, user: User, current: str, new: str, ip: str | None = None) -> None:
    if not verify_password(user.password_hash, current):
        raise AppError(400, "wrong_password", "Your current password is incorrect.")
    set_password(db, user, new)
    _record(db, user, "password_changed", ip, by=user)


def purge_expired(db: Session, now: datetime) -> int:
    """Expired sessions and reset links have no use; keep a week of them for questions."""
    removed = 0
    for table in (RefreshToken, PasswordResetToken):
        result = db.execute(delete(table).where(table.expires_at < now - KEEP_EXPIRED))
        removed += int(getattr(result, "rowcount", 0) or 0)
    return removed


def create_reset_link(db: Session, user: User) -> str:
    """A one-time link to choose a new password. Whoever holds it can take over the account, so it's
    never logged. It's emailed to its owner, or shown once to an admin who gave their own password
    (`services/accounts.py`) or who works on the server (`cli.py`)."""
    raw = new_opaque_token()
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=sha256_hex(raw),
            expires_at=clock.now() + timedelta(minutes=get_settings().password_reset_minutes),
        )
    )
    # After a #, so the token isn't sent to our server (and its access log) when the page opens.
    return updates.site_url(f"/reset-password#token={raw}")


def request_password_reset(db: Session, email: str, ip: str | None = None) -> mailer.Email | None:
    """The email to send, if any. Without email set up, admins are asked to help instead."""
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None or not user.is_active:
        return None
    if mailer.enabled():
        recent = db.scalar(
            select(func.count())
            .select_from(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.created_at > clock.now() - timedelta(hours=1),
            )
        )
        if (recent or 0) >= RESET_EMAILS_PER_HOUR:
            return None
        minutes = get_settings().password_reset_minutes
        message = mailer.Email(
            to=user.email,
            subject="Reset your NextBanyan password",
            heading="Choose a new password",
            intro=f"This link works once, for {minutes} minutes.",
            button=("Choose a new password", create_reset_link(db, user)),
            footer="Didn't ask for this? Ignore this email: your password stays the same.",
        )
        _record(db, user, "password_reset_requested", ip, by=None)
        return message
    _record(db, user, "password_reset_requested", ip, by=None)
    notifications.notify_admins(
        db,
        "password_reset_requested",
        "Password reset requested",
        f"{user.full_name} ({user.email}) can't log in, and email isn't set up yet. Check that "
        "it's really them, for example by calling the number you know. Then open their account "
        "page, create a password link and send it to them.",
        f"/admin/users/{user.id}",
    )
    return None


def reset_password(db: Session, raw: str, new_password: str, ip: str | None = None) -> None:
    row = db.scalar(
        select(PasswordResetToken)
        .where(PasswordResetToken.token_hash == sha256_hex(raw))
        .with_for_update()
    )
    if row is None or row.used_at is not None or row.expires_at <= clock.now():
        raise AppError(
            400, "invalid_token", "This reset link is invalid or has expired. Ask for a new one."
        )
    user = db.get(User, row.user_id)
    if user is None or not user.is_active:
        raise AppError(400, "invalid_token", "This reset link is invalid or has expired.")
    row.used_at = clock.now()
    set_password(db, user, new_password)
    _record(db, user, "password_reset", ip, by=user)
    db.commit()


def build_me(db: Session, user: User) -> MeOut:
    opened = acting.current(db)
    me = MeOut(
        user=UserOut.model_validate(user),
        unread_notifications=notifications.unread_count(db, user.id),
        updates=updates.overview(db, user),
        opened_by=OpenedBy(name=opened.admin_name, until=opened.until) if opened else None,
    )
    if user.role == Role.business_owner:
        business = db.scalar(
            select(Business)
            .where(Business.owner_user_id == user.id)
            .order_by(Business.created_at)
            .limit(1)
        )
        if business is not None:
            branch_count = db.scalar(
                select(func.count()).select_from(Branch).where(Branch.business_id == business.id)
            )
            me.business = BusinessBrief(
                id=business.id,
                name=business.name,
                category=business.category,
                status=business.status,
                branch_count=branch_count or 0,
            )
    elif user.role == Role.influencer:
        profile = db.scalar(select(InfluencerProfile).where(InfluencerProfile.user_id == user.id))
        if profile is not None:
            me.influencer = InfluencerBrief(
                id=profile.id,
                handle=profile.handle,
                display_name=profile.display_name,
                account_type=profile.account_type,
                verification_status=profile.verification_status,
                submitted_at=profile.submitted_at,
                has_audience=bool(
                    profile.city_shares or profile.locality_shares or profile.age_shares
                ),
            )
    elif user.role == Role.business_staff:
        rows = db.execute(
            select(Branch, Business.name)
            .join(BranchStaff, BranchStaff.branch_id == Branch.id)
            .join(Business, Business.id == Branch.business_id)
            .where(BranchStaff.user_id == user.id, Branch.is_active.is_(True))
            .order_by(Branch.name)
        ).all()
        me.staff_branches = [
            StaffBranchBrief(
                id=branch.id,
                name=branch.name,
                business_id=branch.business_id,
                business_name=business_name,
                locality_name=branch.locality.name,
            )
            for branch, business_name in rows
        ]
    return me
