"""People's accounts, for the NextBanyan team: finding, adding, changing, switching off and opening
them.

An admin can do anything here, with three brakes. What would outlast a stolen session (a new admin,
a changed email, a password link, a deletion, a message to everyone) needs the admin's own
password. Nobody can switch off their own account, so there's always an admin left. And everything
is recorded, also what an admin does inside an account they opened (`core/acting.py`).
"""

import secrets
import uuid
from datetime import timedelta
from typing import Any, Literal

from sqlalchemy import Select, and_, delete, exists, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import acting, clock, devices, storage
from app.core.acting import Acting
from app.core.config import get_settings
from app.core.errors import AppError, conflict, forbidden, not_found
from app.core.security import create_access_token
from app.models import (
    AuditLog,
    Branch,
    BranchStaff,
    Business,
    Campaign,
    InfluencerPayout,
    InfluencerProfile,
    Invoice,
    LaunchCampaign,
    Notification,
    PasswordResetToken,
    RefreshToken,
    UpdateChannel,
    User,
)
from app.models.enums import ChannelKind, Role
from app.schemas.accounts import (
    AccountBranch,
    AccountBusiness,
    AccountCreator,
    AccountIn,
    AccountListItem,
    AccountOut,
    AccountUpdate,
    AnnouncementIn,
    DeviceOut,
    PasswordLink,
)
from app.schemas.common import PageParams
from app.services import audit, auth, mailer, notifications

OPEN_FOR = timedelta(hours=1)
TELL_AGAIN_AFTER = timedelta(days=1)  # one notice a day is enough while we're helping someone

Sort = Literal["newest", "last_login", "name"]


def _record(db: Session, admin: User, user: User, action: str, ip: str | None, **data: Any) -> None:
    audit.record(
        db,
        actor_id=admin.id,
        action=f"user.{action}",
        entity_type="user",
        entity_id=user.id,
        data=data,
        ip=ip,
    )


# ---- finding ---------------------------------------------------------------------------------


def _belongs_to() -> Any:
    """The business they own or work for, or their @handle."""
    owns = (
        select(func.min(Business.name))
        .where(Business.owner_user_id == User.id)
        .correlate(User)
        .scalar_subquery()
    )
    handle = (
        select("@" + InfluencerProfile.handle)
        .where(InfluencerProfile.user_id == User.id)
        .correlate(User)
        .scalar_subquery()
    )
    works_for = (
        select(func.string_agg(Business.name.distinct(), ", "))
        .join(Branch, Branch.business_id == Business.id)
        .join(BranchStaff, BranchStaff.branch_id == Branch.id)
        .where(BranchStaff.user_id == User.id)
        .correlate(User)
        .scalar_subquery()
    )
    return func.coalesce(owns, handle, works_for)


def _find(q: str | None, role: Role | None, is_active: bool | None) -> Select[Any]:
    belongs_to = _belongs_to().label("belongs_to")
    stmt = select(User, belongs_to)
    if role is not None:
        stmt = stmt.where(User.role == role)
    if is_active is not None:
        stmt = stmt.where(User.is_active.is_(is_active))
    if q and (words := q.strip().lstrip("@")):
        columns = (User.full_name, User.email, User.phone, _belongs_to())
        stmt = stmt.where(or_(*(c.icontains(words, autoescape=True) for c in columns)))
    return stmt


def find(
    db: Session,
    params: PageParams,
    q: str | None = None,
    role: Role | None = None,
    is_active: bool | None = None,
    sort: Sort = "newest",
) -> tuple[list[AccountListItem], int]:
    stmt = _find(q, role, is_active)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    order = {
        "newest": (User.created_at.desc(),),
        "last_login": (User.last_login_at.desc().nulls_last(), User.created_at.desc()),
        "name": (func.lower(User.full_name),),
    }[sort]
    rows = db.execute(
        stmt.order_by(*order, User.id).limit(params.page_size).offset(params.offset)
    ).all()
    items = []
    for user, belongs_to in rows:
        item = AccountListItem.model_validate(user)
        item.belongs_to = belongs_to
        items.append(item)
    return items, total


def get(db: Session, user_id: uuid.UUID) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise not_found("Account")
    return user


def _devices(db: Session, user: User) -> list[DeviceOut]:
    """Logging in starts a family of refresh tokens, each replaced by the next while it's used."""
    token = RefreshToken
    live = and_(token.revoked_at.is_(None), token.expires_at > clock.now())
    rows = db.execute(
        select(
            func.min(token.created_at),
            func.max(token.created_at).label("last_used"),
            func.max(token.user_agent).filter(live),
        )
        .where(token.user_id == user.id)
        .group_by(token.family_id)
        .having(func.bool_or(live))
        .order_by(func.max(token.created_at).desc())
    ).all()
    return [
        DeviceOut(name=devices.describe(agent), since=since, last_used_at=last)
        for since, last, agent in rows
    ]


def account_out(db: Session, user: User, viewer: User) -> AccountOut:
    business = db.scalar(select(Business).where(Business.owner_user_id == user.id).limit(1))
    creator = db.scalar(select(InfluencerProfile).where(InfluencerProfile.user_id == user.id))
    branches = db.execute(
        select(Branch, Business.name)
        .join(BranchStaff, BranchStaff.branch_id == Branch.id)
        .join(Business, Business.id == Branch.business_id)
        .where(BranchStaff.user_id == user.id)
        .order_by(Business.name, Branch.name)
    ).all()
    channels = {
        c.kind: c.enabled
        for c in db.scalars(
            select(UpdateChannel).where(
                UpdateChannel.user_id == user.id,
                or_(UpdateChannel.kind == ChannelKind.email, UpdateChannel.address.is_not(None)),
            )
        )
    }
    paused_until = user.login_paused_until
    employers = ", ".join(dict.fromkeys(name for _, name in branches))
    return AccountOut(
        **AccountListItem.model_validate(user).model_dump(exclude={"belongs_to"}),
        belongs_to=(
            business.name if business else f"@{creator.handle}" if creator else employers or None
        ),
        is_you=user.id == viewer.id,
        email_confirmed=user.email_verified_at is not None,
        email_updates=channels.get(ChannelKind.email, False),
        whatsapp_updates=channels.get(ChannelKind.whatsapp, False),
        login_paused_until=paused_until if paused_until and paused_until > clock.now() else None,
        devices=_devices(db, user),
        business=AccountBusiness.model_validate(business) if business else None,
        creator=AccountCreator.model_validate(creator) if creator else None,
        branches=[
            AccountBranch(
                id=b.id, name=b.name, business_id=b.business_id, business_name=business_name
            )
            for b, business_name in branches
        ],
    )


# ---- adding and changing ---------------------------------------------------------------------


def _tell_other_admins(db: Session, admin: User, title: str, user: User) -> None:
    """Whoever takes over one admin's login can't quietly add their own."""
    for other in db.scalars(
        select(User.id).where(
            User.role == Role.admin, User.is_active.is_(True), User.id.not_in([admin.id, user.id])
        )
    ):
        notifications.notify(
            db,
            other,
            "admin_changed",
            title,
            f"Done by {admin.full_name}. If that's unexpected, disable both accounts and look at "
            "the activity log.",
            f"/admin/users/{user.id}",
        )


def create(db: Session, admin: User, data: AccountIn, ip: str | None) -> tuple[User, str]:
    """Returns the account and its temporary password. Owners and creators then fill in their
    business or profile when they first log in."""
    if data.role == Role.admin:
        auth.confirm_password(admin, data.your_password)
    branches = db.scalars(select(Branch).where(Branch.id.in_(data.branch_ids))).all()
    if data.role == Role.business_staff:
        if not branches or len(branches) != len(set(data.branch_ids)):
            raise AppError(422, "validation_error", "Choose at least one branch they work at.")
        if len({b.business_id for b in branches}) > 1:
            raise AppError(422, "validation_error", "Choose branches of one business.")
    password = secrets.token_urlsafe(10)
    user = auth.create_user(
        db,
        email=data.email,
        password=password,
        full_name=data.full_name,
        role=data.role,
        phone=data.phone,
    )
    if data.role == Role.business_staff:
        db.add_all(BranchStaff(branch_id=b.id, user_id=user.id) for b in branches)
    _record(db, admin, user, "created", ip, role=user.role)
    if user.role == Role.admin:
        _tell_other_admins(db, admin, f"{user.full_name} ({user.email}) is now an admin", user)
    db.flush()
    return user, password


def update_details(
    db: Session, admin: User, user: User, data: AccountUpdate, ip: str | None
) -> mailer.Email | None:
    """Returns the email to send to an address that was just replaced, if email is set up."""
    values: dict[str, str | None] = data.model_dump(
        exclude_unset=True, include={"full_name", "phone"}
    )
    if values.get("full_name", "") is None:
        del values["full_name"]
    auth.update_account(db, user, values, admin, ip)
    if data.email is None or data.email == user.email:
        return None
    auth.confirm_password(admin, data.your_password)
    if db.scalar(select(User.id).where(User.email == data.email)) is not None:
        raise conflict("Another account already has this email.", code="email_taken")
    old, user.email = user.email, data.email
    # The new address isn't confirmed yet, and links sent to the old one mustn't work any more.
    user.email_verified_at = None
    db.execute(
        delete(UpdateChannel).where(
            UpdateChannel.user_id == user.id, UpdateChannel.kind == ChannelKind.email
        )
    )
    db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=clock.now())
    )
    _record(db, admin, user, "email_changed", ip, email={"old": old, "new": user.email})
    if user.role == Role.admin:
        _tell_other_admins(db, admin, f"{user.full_name}'s login email changed", user)
    if not mailer.enabled():
        return None
    return mailer.Email(
        to=old,
        subject="Your NextBanyan email was changed",
        heading="Your email was changed",
        intro=f"The NextBanyan team changed the email of {user.full_name}'s account. You log in "
        "with the new one from now on.",
        footer="Didn't ask for this? Reply to this email right away.",
    )


def _keep_an_admin(db: Session, admin: User, user: User, what: str) -> None:
    """Two admins switching each other off at the same moment take turns, so one stays."""
    if user.id == admin.id:
        raise conflict(f"You can't {what} your own account.", code="your_own_account")
    if user.role != Role.admin:
        return
    still_active = db.scalars(
        select(User)
        .where(User.role == Role.admin, User.is_active.is_(True))
        .order_by(User.id)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    ).all()
    if admin.id not in {a.id for a in still_active}:
        raise forbidden("Your own account was just disabled.")


def set_active(
    db: Session, admin: User, user: User, is_active: bool, reason: str | None, ip: str | None
) -> None:
    _keep_an_admin(db, admin, user, "disable")
    if user.is_active == is_active:
        return
    user.is_active = is_active
    if is_active:
        user.failed_logins, user.login_paused_until = 0, None
    else:
        auth.sign_out_everywhere(db, user)
    _record(db, admin, user, "enabled" if is_active else "disabled", ip, reason=reason)
    if user.role == Role.admin:
        what = "enabled again" if is_active else "disabled"
        _tell_other_admins(db, admin, f"{user.full_name}'s admin account was {what}", user)


def sign_out(db: Session, admin: User, user: User, ip: str | None) -> None:
    """On every device. Also lets them try again after too many wrong passwords."""
    if user.id == admin.id:
        raise conflict(
            "Change your password on your account page: that signs out your other devices.",
            code="your_own_account",
        )
    auth.sign_out_everywhere(db, user)
    user.failed_logins, user.login_paused_until = 0, None
    _record(db, admin, user, "signed_out", ip)


def password_link(
    db: Session, admin: User, user: User, your_password: str | None, ip: str | None
) -> PasswordLink:
    """For someone who can't log in. The admin checks it's really them and sends them the link."""
    auth.confirm_password(admin, your_password)
    if not user.is_active:
        raise conflict("This account is disabled. Enable it first.", code="account_disabled")
    url = auth.create_reset_link(db, user)
    _record(db, admin, user, "reset_link_created", ip)
    if user.role == Role.admin and user.id != admin.id:
        title = f"A password link was created for {user.full_name}'s admin account"
        _tell_other_admins(db, admin, title, user)
    lifetime = timedelta(minutes=get_settings().password_reset_minutes)
    return PasswordLink(url=url, expires_at=clock.now() + lifetime)


def send_message(
    db: Session, admin: User, user: User, title: str, body: str, ip: str | None
) -> None:
    """In the app, and by email when they've turned that on."""
    notifications.notify(db, user.id, "team_message", title, body, "/app/notifications")
    _record(db, admin, user, "message_sent", ip, title=title, message=body)


EVERYONE = {
    None: "everyone",
    Role.business_owner: "all business owners",
    Role.business_staff: "all counter staff",
    Role.influencer: "all creators",
}


def message_everyone(db: Session, admin: User, data: AnnouncementIn, ip: str | None) -> int:
    """To everyone who can log in, or everyone with one role. It can't be taken back, so it needs
    the admin's password. Returns how many people got it."""
    auth.confirm_password(admin, data.your_password)
    stmt = select(User.id).where(User.is_active.is_(True), User.role != Role.admin)
    if data.role is not None:
        stmt = stmt.where(User.role == data.role)
    people = db.scalars(stmt).all()
    for user_id in people:
        notifications.notify(
            db, user_id, "team_message", data.title, data.body, "/app/notifications"
        )
    if people:
        audit.record(
            db,
            actor_id=admin.id,
            action="message.sent",
            entity_type="message",
            entity_id=None,
            data={
                "to": EVERYONE[data.role],
                "people": len(people),
                "title": data.title,
                "message": data.body,
            },
            ip=ip,
        )
    return len(people)


# ---- opening ---------------------------------------------------------------------------------


def open_account(db: Session, admin: User, user: User, ip: str | None) -> str:
    """Lets the admin use the account for an hour, as if they were this person. Returns the access
    token for it; the admin's own login stays underneath and takes over again afterwards."""
    if user.role == Role.admin:
        raise forbidden("Admin accounts can't be opened. They can already see everything you can.")
    if not user.is_active:
        raise conflict("This account is disabled. Enable it first.", code="account_disabled")
    token, until = create_access_token(
        user.id, user.role.value, opened_by=admin.id, lifetime=OPEN_FOR
    )
    _record(db, admin, user, "account_opened", ip, until=until)
    told = db.scalar(
        select(Notification.id)
        .where(
            Notification.user_id == user.id,
            Notification.type == "account_opened",
            Notification.created_at > clock.now() - TELL_AGAIN_AFTER,
        )
        .limit(1)
    )
    if told is None:
        notifications.notify(
            db,
            user.id,
            "account_opened",
            "The NextBanyan team opened your account",
            "We do this to help you or to check something. Whatever we do there is recorded as "
            "done by us. Questions? Contact us.",
            "/app/account",
        )
    acting.begin(db, Acting(admin.id, admin.full_name, until))
    return token


# ---- deleting --------------------------------------------------------------------------------


def _has_history() -> AppError:
    return conflict(
        "This account has campaigns, deals, bills or payments, and those records have to stay. "
        "Disable it instead: then nobody can log in to it any more.",
        code="has_history",
    )


def _something_happened(business: Business) -> Any:
    """Deleting a business would take its campaigns with it, so there may not be any."""
    return or_(
        *(
            exists().where(table.business_id == business.id)
            for table in (Campaign, LaunchCampaign, Invoice, InfluencerPayout)
        )
    )


def delete_account(
    db: Session, admin: User, user: User, your_password: str | None, ip: str | None
) -> None:
    """Removes an account that was never used for anything: a mistake, a test, or someone who left
    before they started. Commits, and then deletes the pictures they uploaded."""
    auth.confirm_password(admin, your_password)
    if user.role == Role.admin:  # what they did would no longer show who did it
        raise conflict("Admin accounts can't be deleted. Disable it instead.", code="admin_account")
    profile = db.scalar(select(InfluencerProfile).where(InfluencerProfile.user_id == user.id))
    pictures = [profile.insights_screenshot_path] if profile else []
    pictures += [image.path for image in profile.portfolio] if profile else []
    business = db.scalar(select(Business).where(Business.owner_user_id == user.id))
    name, role = user.full_name, user.role
    gone = [user.id]
    theirs = [profile.id] if profile else []
    try:
        if business is not None:
            if db.scalar(select(_something_happened(business))):
                raise _has_history()
            theirs += [business.id, *(branch.id for branch in business.branches)]
            gone += db.scalars(
                select(BranchStaff.user_id)
                .join(Branch, Branch.id == BranchStaff.branch_id)
                .where(Branch.business_id == business.id)
                .distinct()
            )
            db.execute(delete(Business).where(Business.id == business.id))
        db.execute(delete(User).where(User.id.in_(gone)))
        db.flush()
    except IntegrityError as exc:  # something still points at them
        db.rollback()
        raise _has_history() from exc
    # What was recorded about them goes too: their details aren't ours to keep any longer.
    db.execute(
        delete(AuditLog)
        .where(AuditLog.entity_id.in_([str(i) for i in gone + theirs]))
        .execution_options(synchronize_session=False)
    )
    staff = {"staff_accounts": len(gone) - 1} if len(gone) > 1 else {}
    audit.record(
        db,
        actor_id=admin.id,
        action="user.deleted",
        entity_type="user",
        entity_id=user.id,
        data={"name": name, "role": role, **staff},
        ip=ip,
    )
    db.commit()
    for path in pictures:
        storage.delete(path)
