"""Public offer pages and one-time codes (BRIEF §7.5)."""

import re
import secrets
import uuid
from datetime import timedelta

from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import clock
from app.core.config import get_settings
from app.core.errors import AppError, conflict, not_found
from app.core.security import hmac_hash
from app.core.validators import normalize_indian_phone
from app.models import Branch, Campaign, Deal, OfferCode, Redemption, User
from app.models.enums import CodeStatus
from app.schemas.offer import OfferBranch, OfferBusiness, OfferInfluencer, OfferOut
from app.schemas.records import CodeOut
from app.services import access, audit
from app.services.issuing import REASON_MESSAGES, deal_block_reason

# Crockford base32 without the characters people confuse: no 0/O, no 1/I/L (and no U).
ALPHABET = "23456789ABCDEFGHJKMNPQRSTVWXYZ"
PREFIX = "NXB-"
OLD_PREFIX = "DBL-"  # before the product was renamed; customers may still show one
LENGTH = 6
MAX_ATTEMPTS = 8
_CODE_RE = re.compile(rf"^{PREFIX}[{ALPHABET}]{{{LENGTH}}}$")


def generate_code() -> str:
    return PREFIX + "".join(secrets.choice(ALPHABET) for _ in range(LENGTH))


def normalize_code(raw: str) -> str | None:
    """'nxb-7kq 2mx', 'NXB7KQ2MX', '7kq2mx' → 'NXB-7KQ2MX'. Returns None if it can't be a code."""
    text = re.sub(r"[^A-Za-z0-9]", "", raw or "").upper()
    if len(text) == LENGTH + 3 and text[:3] in (PREFIX[:3], OLD_PREFIX[:3]):
        text = text[3:]
    code = PREFIX + text
    return code if _CODE_RE.match(code) else None


def deal_for_slug(db: Session, slug: str) -> Deal:
    deal = db.scalar(select(Deal).where(Deal.slug == slug.lower()))
    if deal is None:
        raise not_found("Offer")
    return deal


def offer_out(db: Session, deal: Deal) -> OfferOut:
    campaign = deal.campaign
    branches = db.scalars(
        select(Branch).where(Branch.id.in_(campaign.branch_ids), Branch.is_active.is_(True))
    ).all()
    order = {bid: i for i, bid in enumerate(campaign.branch_ids)}
    reason = deal_block_reason(db, deal)
    influencer = deal.influencer
    assert deal.slug is not None
    return OfferOut(
        slug=deal.slug,
        title=campaign.title,
        offer_text=campaign.offer_text,
        terms=campaign.terms,
        business=OfferBusiness(
            name=campaign.business.name,
            category=campaign.business.category.value,
            logo_url=campaign.business.logo_url,
        ),
        branches=[
            OfferBranch(
                name=b.name,
                address=b.address,
                locality_name=b.locality.name,
                city_name=b.locality.city.name,
            )
            for b in sorted(branches, key=lambda b: order.get(b.id, 0))
        ],
        influencer=OfferInfluencer(
            handle=influencer.handle,
            display_name=influencer.display_name,
            avatar_url=influencer.avatar_url,
            platform=influencer.platform.value,
        ),
        starts_at=campaign.starts_at,
        ends_at=campaign.ends_at,
        code_expiry_hours=campaign.code_expiry_hours,
        require_phone=campaign.require_phone,
        min_bill_paise=campaign.min_bill_paise,
        available=reason is None,
        unavailable_reason=reason,
        message=REASON_MESSAGES.get(reason) if reason else None,
    )


def _check_rate_limits(db: Session, deal: Deal, ip_hash: str | None) -> None:
    settings = get_settings()
    since = clock.now() - timedelta(hours=1)
    if ip_hash is not None:
        from_ip = db.scalar(
            select(func.count())
            .select_from(OfferCode)
            .where(OfferCode.ip_hash == ip_hash, OfferCode.issued_at >= since)
        )
        if (from_ip or 0) >= settings.code_ip_limit_per_hour:
            raise AppError(
                429, "too_many_codes", "Too many codes from this network. Try again in an hour."
            )
    for_deal = db.scalar(
        select(func.count())
        .select_from(OfferCode)
        .where(OfferCode.deal_id == deal.id, OfferCode.issued_at >= since)
    )
    if (for_deal or 0) >= settings.code_deal_limit_per_hour:
        raise AppError(429, "offer_busy", "This offer is very busy right now. Try again soon.")


def issue_code(
    db: Session,
    deal: Deal,
    *,
    phone: str | None,
    ip: str | None,
    user_agent: str | None,
) -> OfferCode:
    now = clock.now()
    # Serialise issuing per campaign so budget and max-redemption checks can't be raced.
    campaign = db.scalar(
        select(Campaign).where(Campaign.id == deal.campaign_id).with_for_update(of=Campaign)
    )
    assert campaign is not None
    reason = deal_block_reason(db, deal, now)
    if reason is not None:
        raise AppError(409, "offer_ended", REASON_MESSAGES[reason], {"reason": reason})

    phone_hash: str | None = None
    if campaign.require_phone:
        if not phone:
            raise AppError(422, "phone_required", "Enter your mobile number to get a code.")
        try:
            phone_hash = hmac_hash(normalize_indian_phone(phone), "phone")
        except ValueError as exc:
            raise AppError(422, "invalid_phone", str(exc)) from exc
        active = db.scalar(
            select(OfferCode).where(
                OfferCode.deal_id == deal.id,
                OfferCode.phone_hash == phone_hash,
                OfferCode.status == CodeStatus.issued,
                OfferCode.expires_at > now,
            )
        )
        if active is not None:
            raise AppError(
                409,
                "phone_has_code",
                "This number already has an active code for this offer. "
                "Use that one, or try again after it expires.",
                {"expires_at": active.expires_at.isoformat()},
            )

    ip_hash = hmac_hash(ip, "ip") if ip else None
    _check_rate_limits(db, deal, ip_hash)

    expires_at = min(now + timedelta(hours=campaign.code_expiry_hours), campaign.ends_at)
    for _ in range(MAX_ATTEMPTS):
        code = OfferCode(
            deal_id=deal.id,
            code=generate_code(),
            status=CodeStatus.issued,
            issued_at=now,
            expires_at=expires_at,
            phone_hash=phone_hash,
            ip_hash=ip_hash,
            ua_hash=hmac_hash(user_agent, "ua") if user_agent else None,
        )
        try:
            with db.begin_nested():
                db.add(code)
            return code
        except IntegrityError:
            continue  # extremely unlikely collision: try a new code
    raise AppError(503, "code_unavailable", "Couldn't create a code right now. Please try again.")


def effective_status(code: OfferCode) -> CodeStatus:
    """An issued code past its expiry is expired even before the hourly job marks it."""
    if code.status == CodeStatus.issued and code.expires_at <= clock.now():
        return CodeStatus.expired
    return code.status


def has_status(status: CodeStatus) -> ColumnElement[bool]:
    """`effective_status`, for a query."""
    issued = OfferCode.status == CodeStatus.issued
    over = OfferCode.expires_at <= clock.now()
    if status == CodeStatus.issued:
        return and_(issued, ~over)
    if status == CodeStatus.expired:
        return or_(OfferCode.status == status, and_(issued, over))
    return OfferCode.status == status


def cancel(db: Session, admin: User, code_id: uuid.UUID, reason: str, ip: str | None) -> OfferCode:
    """An admin stops a code that isn't used yet. A used one has a bill: cancel that instead."""
    code = db.get(OfferCode, code_id)
    if code is None:
        raise not_found("Code")
    access.lock_row(db, code)
    if (status := effective_status(code)) != CodeStatus.issued:
        what = {CodeStatus.redeemed: "used", CodeStatus.expired: "expired"}.get(status, "cancelled")
        raise conflict(f"This code is already {what}.", code="code_closed")
    code.status = CodeStatus.void
    audit.record(
        db,
        actor_id=admin.id,
        action="code.cancelled",
        entity_type="code",
        entity_id=code.id,
        data={"reason": reason},
        ip=ip,
    )
    return code


def codes_out(db: Session, codes: list[OfferCode]) -> list[CodeOut]:
    used = select(Redemption).where(Redemption.code_id.in_([c.id for c in codes]))
    bills = {bill.code_id: bill for bill in db.scalars(used)}
    out = []
    for code in codes:
        bill, campaign = bills.get(code.id), code.deal.campaign
        out.append(
            CodeOut(
                id=code.id,
                code=code.code,
                status=effective_status(code),
                issued_at=code.issued_at,
                expires_at=code.expires_at,
                redeemed_at=code.redeemed_at,
                deal_id=code.deal_id,
                campaign_id=campaign.id,
                campaign_title=campaign.title,
                business_name=campaign.business.name,
                influencer_handle=code.deal.influencer.handle,
                bill_amount_paise=bill.bill_amount_paise if bill else None,
                bill_status=bill.status if bill else None,
            )
        )
    return out


def public_code_status(db: Session, deal: Deal, raw_code: str) -> OfferCode:
    code_text = normalize_code(raw_code)
    code = (
        db.scalar(
            select(OfferCode).where(OfferCode.code == code_text, OfferCode.deal_id == deal.id)
        )
        if code_text
        else None
    )
    if code is None:
        raise not_found("Code")
    return code
