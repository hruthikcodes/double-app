"""Creator profiles (influencers, pages and meme designers), audience data, insights screenshots,
portfolios, the bio-code ownership check and admin verification."""

import hashlib
import json
import secrets
import uuid
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import clock, storage
from app.core.errors import AppError, conflict, not_found
from app.models import (
    AudienceAgeShare,
    AudienceCityShare,
    AudienceLocalityShare,
    City,
    Deal,
    InfluencerProfile,
    Locality,
    PortfolioImage,
    User,
)
from app.models.enums import AccountType, DealStatus, Platform, VerificationStatus
from app.schemas.common import PageParams
from app.schemas.geo import CityOut
from app.schemas.influencer import (
    AdminInfluencerListItem,
    AdminInfluencerOut,
    AgeShareOut,
    AudienceIn,
    AudienceOut,
    CityShareOut,
    InfluencerProfileIn,
    InfluencerProfileOut,
    InfluencerProfileUpdate,
    LocalityShareOut,
    OwnershipDecision,
    PortfolioImageOut,
    VerificationDecision,
)
from app.services import audit, instagram_accounts, notifications
from app.services.codes import ALPHABET

AGE_ORDER = ["13-17", "18-24", "25-34", "35-44", "45+"]
OWNERSHIP_PREFIX = "BANYAN-"
OWNERSHIP_LENGTH = 6
PORTFOLIO_MIN = 3  # pieces of work before a designer can be verified
PORTFOLIO_MAX = 8


def new_ownership_code(db: Session) -> str:
    """A code like BANYAN-7KQ2MX that the creator adds to their bio to prove they run the page."""
    while True:
        code = OWNERSHIP_PREFIX + "".join(secrets.choice(ALPHABET) for _ in range(OWNERSHIP_LENGTH))
        taken = db.scalar(
            select(InfluencerProfile.id).where(InfluencerProfile.ownership_code == code)
        )
        if taken is None:
            return code


def audience_out(db: Session, profile: InfluencerProfile) -> AudienceOut:
    city_ids = {s.city_id for s in profile.city_shares}
    loc_ids = {s.locality_id for s in profile.locality_shares}
    cities = {c.id: c for c in db.scalars(select(City).where(City.id.in_(city_ids)))}
    locs = {loc.id: loc for loc in db.scalars(select(Locality).where(Locality.id.in_(loc_ids)))}
    return AudienceOut(
        cities=sorted(
            (
                CityShareOut(
                    city_id=s.city_id, city_name=cities[s.city_id].name, share_bps=s.share_bps
                )
                for s in profile.city_shares
            ),
            key=lambda x: -x.share_bps,
        ),
        localities=sorted(
            (
                LocalityShareOut(
                    locality_id=s.locality_id,
                    locality_name=locs[s.locality_id].name,
                    city_id=locs[s.locality_id].city_id,
                    city_name=locs[s.locality_id].city.name,
                    share_bps=s.share_bps,
                )
                for s in profile.locality_shares
            ),
            key=lambda x: -x.share_bps,
        ),
        ages=sorted(
            (AgeShareOut(bracket=s.bracket, share_bps=s.share_bps) for s in profile.age_shares),
            key=lambda x: AGE_ORDER.index(x.bracket.value),
        ),
    )


def profile_out(db: Session, profile: InfluencerProfile) -> InfluencerProfileOut:
    home_city = db.get(City, profile.home_city_id) if profile.home_city_id else None
    return InfluencerProfileOut(
        id=profile.id,
        user_id=profile.user_id,
        display_name=profile.display_name,
        handle=profile.handle,
        platform=profile.platform,
        profile_url=profile.profile_url,
        niches=list(profile.niches),
        follower_count=profile.follower_count,
        bio=profile.bio,
        avatar_url=profile.avatar_url,
        home_city=CityOut.model_validate(home_city) if home_city else None,
        account_type=profile.account_type,
        languages=list(profile.languages),
        content_rating=profile.content_rating,
        median_reach=profile.median_reach,
        avg_shares=profile.avg_shares,
        rate_post_paise=profile.rate_post_paise,
        rate_story_paise=profile.rate_story_paise,
        rate_reel_paise=profile.rate_reel_paise,
        payout_upi=profile.payout_upi,
        ownership_code=profile.ownership_code,
        ownership_verified_at=profile.ownership_verified_at,
        verification_status=profile.verification_status,
        verification_note=profile.verification_note,
        has_insights=profile.insights_screenshot_path is not None,
        submitted_at=profile.submitted_at,
        verified_at=profile.verified_at,
        created_at=profile.created_at,
        audience=audience_out(db, profile),
        portfolio=[PortfolioImageOut.model_validate(i) for i in profile.portfolio]
        if profile.is_designer
        else [],
        instagram=instagram_accounts.overview(db, profile),
    )


def admin_profile_out(db: Session, profile: InfluencerProfile) -> AdminInfluencerOut:
    user = db.get(User, profile.user_id)
    assert user is not None
    return AdminInfluencerOut(
        **profile_out(db, profile).model_dump(),
        user_email=user.email,
        user_full_name=user.full_name,
        review_key=review_key(profile),
    )


def review_key(profile: InfluencerProfile) -> str:
    """Stands for everything the team checks. Approvals carry the key of what was on screen, so a
    page can't show its own handle and swap in a famous one just before the button is pressed."""
    seen = [
        profile.handle,
        profile.platform,
        profile.profile_url,
        profile.account_type,
        _numbers(profile),
        profile.insights_screenshot_path,
        *(sorted(shares) for shares in _audience_signature(profile)),
        sorted(str(image.id) for image in profile.portfolio),
    ]
    return hashlib.sha256(json.dumps(seen).encode()).hexdigest()[:16]


def _require_unchanged(profile: InfluencerProfile, key: str | None) -> None:
    if key != review_key(profile):
        raise conflict(
            f"@{profile.handle} changed while you were looking. Check it again before approving.",
            code="profile_changed",
        )


def handle_available(db: Session, handle: str, exclude: uuid.UUID | None = None) -> bool:
    stmt = select(InfluencerProfile.id).where(InfluencerProfile.handle == handle)
    if exclude is not None:
        stmt = stmt.where(InfluencerProfile.id != exclude)
    return db.scalar(stmt) is None


def _check_city(db: Session, city_id: uuid.UUID | None) -> None:
    if city_id is not None and db.get(City, city_id) is None:
        raise AppError(422, "validation_error", "Choose a city from the list.")


def _record(
    db: Session,
    profile: InfluencerProfile,
    actor: User,
    action: str,
    ip: str | None,
    **data: Any,
) -> None:
    audit.record(
        db,
        actor_id=actor.id,
        action=f"influencer.{action}",
        entity_type="influencer_profile",
        entity_id=profile.id,
        data=data,
        ip=ip,
    )


def create_profile(
    db: Session, user: User, data: InfluencerProfileIn, ip: str | None = None
) -> InfluencerProfile:
    if db.scalar(select(InfluencerProfile.id).where(InfluencerProfile.user_id == user.id)):
        raise conflict("You already have a profile.", code="profile_exists")
    if not handle_available(db, data.handle):
        raise conflict("That handle is already taken on NextBanyan.", code="handle_taken")
    _check_city(db, data.home_city_id)
    values = data.model_dump()
    values["niches"] = [n.value for n in data.niches]
    values["languages"] = list(dict.fromkeys(lang.value for lang in data.languages))
    profile = InfluencerProfile(user_id=user.id, ownership_code=new_ownership_code(db), **values)
    db.add(profile)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise conflict("That handle is already taken on NextBanyan.", code="handle_taken") from exc
    _record(
        db,
        profile,
        user,
        "created",
        ip,
        handle=profile.handle,
        account_type=profile.account_type,
        follower_count=profile.follower_count,
    )
    return profile


def _send_back_for_review(
    db: Session, profile: InfluencerProfile, actor: User, note: str, reason: str
) -> None:
    profile.verification_status = VerificationStatus.pending
    profile.verified_at = None
    profile.verification_note = note
    audit.record(
        db,
        actor_id=actor.id,
        action="influencer.reverification_required",
        entity_type="influencer_profile",
        entity_id=profile.id,
        data={"reason": reason},
    )
    notifications.notify_admins(
        db,
        "verification_requested",
        f"@{profile.handle} changed their {reason.replace('_', ' ')}",
        "Their profile is back in the verification queue.",
        f"/admin/verification/{profile.id}",
    )


def update_profile(
    db: Session,
    profile: InfluencerProfile,
    data: InfluencerProfileUpdate,
    actor: User,
    ip: str | None = None,
) -> InfluencerProfile:
    changes = data.model_dump(exclude_unset=True)
    login = instagram_accounts.connected(db, profile)
    if login is not None:
        changes.pop("follower_count", None)  # Instagram tells us
    if changes.get("handle") and not handle_available(db, changes["handle"], exclude=profile.id):
        raise conflict("That handle is already taken on NextBanyan.", code="handle_taken")
    if "home_city_id" in changes:
        _check_city(db, changes["home_city_id"])
    old_handle, old_type = profile.handle, profile.account_type
    old_platform, old_link = profile.platform, profile.profile_url
    approved = profile.approved_numbers or _numbers(profile)
    required = {
        "display_name",
        "handle",
        "platform",
        "niches",
        "follower_count",
        "account_type",
        "languages",
        "content_rating",
    }
    changes = {k: v for k, v in changes.items() if v is not None or k not in required}
    for field in {"niches", "languages"} & changes.keys():
        changes[field] = list(
            dict.fromkeys(v.value if hasattr(v, "value") else v for v in changes[field])
        )
    changed = audit.changes({field: getattr(profile, field) for field in changes}, changes)
    if "home_city_id" in changed:
        old_city, new_city = (
            db.get(City, city_id) if city_id else None
            for city_id in (profile.home_city_id, changes["home_city_id"])
        )
        del changed["home_city_id"]
        changed["home_city"] = {
            "old": old_city.name if old_city else None,
            "new": new_city.name if new_city else None,
        }
    for field, value in changes.items():
        setattr(profile, field, value)
    if changed:
        _record(db, profile, actor, "updated", ip, **changed)
    renamed_there = login is not None and profile.handle == login.username
    moved = profile.platform != old_platform or (profile.handle != old_handle and not renamed_there)
    new_link = profile.profile_url not in (old_link, None) and not _own_link(profile)
    if moved:
        instagram_accounts.disconnect(db, profile, actor, None)
    if moved and profile.ownership_verified_at is not None:
        # The bio code was checked on the old account; check it again on the new one.
        profile.ownership_verified_at = None
        audit.record(
            db,
            actor_id=actor.id,
            action="influencer.ownership_reset",
            entity_type="influencer_profile",
            entity_id=profile.id,
            data={"old_handle": old_handle, "new_handle": profile.handle},
        )
    if profile.account_type != old_type:
        _account_type_changed(db, profile, old_type, actor)
    if profile.verification_status == VerificationStatus.verified:
        profile.approved_numbers = approved
        if moved or new_link:
            _send_back_for_review(
                db,
                profile,
                actor,
                "Your handle, platform or profile link changed; waiting for the NextBanyan team "
                "to re-check.",
                "account",
            )
        elif risen := _risen_numbers(profile, approved):
            _send_back_for_review(
                db,
                profile,
                actor,
                f"Your {' and '.join(risen)} went up a lot. Upload a new insights screenshot; the "
                "NextBanyan team will re-check.",
                "numbers",
            )
    return profile


def _own_link(profile: InfluencerProfile) -> bool:
    """Whether the link simply leads to this handle's page, so there's nothing new to check."""
    parts = urlsplit(profile.profile_url or "")
    site = {Platform.instagram: "instagram.com", Platform.youtube: "youtube.com"}
    return (
        parts.netloc.lower().removeprefix("www.") == site.get(profile.platform)
        and parts.path.strip("/").removeprefix("@").lower() == profile.handle
    )


# Brands choose and pay by these, so "verified" has to mean the team saw them.
CHECKED_NUMBERS = {
    "follower_count": "follower count",
    "median_reach": "reach",
    "avg_shares": "shares per post",
}
NORMAL_GROWTH = 1.25


def _numbers(profile: InfluencerProfile) -> dict[str, int]:
    return {field: getattr(profile, field) or 0 for field in CHECKED_NUMBERS}


def _risen_numbers(profile: InfluencerProfile, approved: dict[str, int]) -> list[str]:
    """Which numbers are now far above what the team approved. Growing a little is normal."""
    return [
        CHECKED_NUMBERS[field]
        for field, value in _numbers(profile).items()
        if value > approved.get(field, 0) * NORMAL_GROWTH
    ]


def _has_evidence(profile: InfluencerProfile) -> bool:
    """Whether the team has what it needs to check this kind of account."""
    if profile.is_designer:
        return len(profile.portfolio) >= PORTFOLIO_MIN
    has_audience = bool(profile.city_shares or profile.locality_shares or profile.age_shares)
    return has_audience and profile.insights_screenshot_path is not None


def _account_type_changed(
    db: Session, profile: InfluencerProfile, old_type: AccountType, actor: User
) -> None:
    """Account type decides which Launch Campaign offers someone gets, so the team re-checks it.
    Designers are checked on their portfolio and everyone else on their audience, so switching
    between the two may need new evidence first."""
    was_verified = profile.verification_status == VerificationStatus.verified
    if AccountType.designer in (profile.account_type, old_type):
        if profile.is_designer and db.scalar(
            select(Deal.id)
            .where(
                Deal.influencer_id == profile.id,
                Deal.status.in_([DealStatus.proposed, DealStatus.countered, DealStatus.accepted]),
            )
            .limit(1)
        ):
            raise conflict(
                "Meme designers don't take local promotions. Finish or decline your deals first.",
                code="open_deals",
            )
        profile.submitted_at = clock.now() if _has_evidence(profile) else None
        if profile.submitted_at is None:
            profile.verification_status = VerificationStatus.pending
            profile.verified_at = None
            profile.verification_note = None
            return
    if was_verified:
        _send_back_for_review(
            db,
            profile,
            actor,
            "Account type changed; waiting for the NextBanyan team to re-check.",
            "account_type",
        )


def decide_ownership(
    db: Session,
    profile: InfluencerProfile,
    decision: OwnershipDecision,
    actor: User,
    ip: str | None,
) -> InfluencerProfile:
    """An admin found (or didn't find) the creator's BANYAN-XXXXXX code in their bio."""
    verified = decision.verified
    if verified:
        _require_unchanged(profile, decision.review_key)
    if profile.ownership_code is None:
        profile.ownership_code = new_ownership_code(db)
    was = profile.ownership_verified_at is not None
    profile.ownership_verified_at = clock.now() if verified else None
    audit.record(
        db,
        actor_id=actor.id,
        action="influencer.ownership_verified" if verified else "influencer.ownership_cleared",
        entity_type="influencer_profile",
        entity_id=profile.id,
        data={"was_verified": was, "handle": profile.handle, "code": profile.ownership_code},
        ip=ip,
    )
    if verified and not was:
        notifications.notify(
            db,
            profile.user_id,
            "ownership_verified",
            f"We confirmed you run @{profile.handle}",
            "You can remove the code from your bio now.",
            "/app/profile",
        )
    return profile


def _audience_signature(profile: InfluencerProfile) -> tuple[frozenset[tuple[str, int]], ...]:
    return (
        frozenset((str(s.city_id), s.share_bps) for s in profile.city_shares),
        frozenset((str(s.locality_id), s.share_bps) for s in profile.locality_shares),
        frozenset((s.bracket.value, s.share_bps) for s in profile.age_shares),
    )


def set_audience(
    db: Session,
    profile: InfluencerProfile,
    data: AudienceIn,
    actor: User,
    ip: str | None = None,
) -> InfluencerProfile:
    city_ids = {c.city_id for c in data.cities}
    loc_ids = {loc.locality_id for loc in data.localities}
    found_cities = set(db.scalars(select(City.id).where(City.id.in_(city_ids))))
    found_locs = set(db.scalars(select(Locality.id).where(Locality.id.in_(loc_ids))))
    if found_cities != city_ids or found_locs != loc_ids:
        raise AppError(422, "validation_error", "Choose cities and areas from the list.")

    before = _audience_signature(profile)
    # Delete old rows first: the unit of work would otherwise INSERT before DELETE and trip the
    # (influencer, city/locality/bracket) unique constraints.
    profile.city_shares.clear()
    profile.locality_shares.clear()
    profile.age_shares.clear()
    db.flush()
    profile.city_shares.extend(
        AudienceCityShare(city_id=c.city_id, share_bps=c.share_bps)
        for c in data.cities
        if c.share_bps > 0
    )
    profile.locality_shares.extend(
        AudienceLocalityShare(locality_id=loc.locality_id, share_bps=loc.share_bps)
        for loc in data.localities
        if loc.share_bps > 0
    )
    profile.age_shares.extend(
        AudienceAgeShare(bracket=a.bracket, share_bps=a.share_bps)
        for a in data.ages
        if a.share_bps > 0
    )
    db.flush()
    changed = before != _audience_signature(profile)
    if changed:
        _record(
            db,
            profile,
            actor,
            "audience_updated",
            ip,
            cities=len(profile.city_shares),
            areas=len(profile.locality_shares),
            age_groups=len(profile.age_shares),
        )
    if changed and profile.verification_status == VerificationStatus.verified:
        # Audience data drives matching, so a verified profile is checked again after edits.
        _send_back_for_review(
            db,
            profile,
            actor,
            "Audience data changed; waiting for the NextBanyan team to re-check.",
            "audience_data",
        )
    return profile


def upload_insights(
    db: Session, profile: InfluencerProfile, data: bytes, actor: User
) -> InfluencerProfile:
    rel = storage.save_image(data, f"insights/{profile.id}")
    old = profile.insights_screenshot_path
    profile.insights_screenshot_path = rel
    profile.submitted_at = clock.now()
    if profile.verification_status == VerificationStatus.rejected:
        profile.verification_status = VerificationStatus.pending
    if profile.verification_status == VerificationStatus.pending:
        notifications.notify_admins(
            db,
            "verification_requested",
            f"@{profile.handle} is waiting for verification",
            "A new insights screenshot was uploaded.",
            f"/admin/verification/{profile.id}",
        )
    audit.record(
        db,
        actor_id=actor.id,
        action="influencer.insights_uploaded",
        entity_type="influencer_profile",
        entity_id=profile.id,
    )
    db.flush()
    storage.delete(old)
    return profile


def _require_designer(profile: InfluencerProfile) -> None:
    if not profile.is_designer:
        raise conflict("Portfolios are for meme designers. Change your account type first.")


def add_portfolio(
    db: Session, profile: InfluencerProfile, images: list[bytes], actor: User
) -> InfluencerProfile:
    """Add samples of a designer's work. The team checks new pieces before brands see them."""
    _require_designer(profile)
    room = PORTFOLIO_MAX - len(profile.portfolio)
    if not images:
        raise AppError(422, "validation_error", "Choose at least one image.")
    if len(images) > room:
        left = f"room for {room} more" if room else "no room for more"
        raise AppError(
            422,
            "portfolio_full",
            f"A portfolio holds {PORTFOLIO_MAX} pieces and there's {left}. Remove one first.",
        )
    paths = [storage.save_image(data, f"portfolio/{profile.id}") for data in images]
    profile.portfolio.extend(PortfolioImage(path=path) for path in paths)
    db.flush()
    audit.record(
        db,
        actor_id=actor.id,
        action="influencer.portfolio_added",
        entity_type="influencer_profile",
        entity_id=profile.id,
        data={"images": len(paths), "total": len(profile.portfolio)},
    )
    if len(profile.portfolio) < PORTFOLIO_MIN:
        return profile
    profile.submitted_at = clock.now()
    if profile.verification_status == VerificationStatus.verified:
        _send_back_for_review(
            db,
            profile,
            actor,
            "New work added; waiting for the NextBanyan team to check it.",
            "portfolio",
        )
        return profile
    profile.verification_status = VerificationStatus.pending
    notifications.notify_admins(
        db,
        "verification_requested",
        f"@{profile.handle} is waiting for verification",
        "A meme designer added their portfolio.",
        f"/admin/verification/{profile.id}",
    )
    return profile


def remove_portfolio_image(
    db: Session, profile: InfluencerProfile, image_id: uuid.UUID, actor: User
) -> InfluencerProfile:
    _require_designer(profile)
    image = next((i for i in profile.portfolio if i.id == image_id), None)
    if image is None:
        raise not_found("Image")
    waiting_or_live = profile.verification_status == VerificationStatus.verified
    if waiting_or_live and len(profile.portfolio) <= PORTFOLIO_MIN:
        raise conflict(
            f"Keep at least {PORTFOLIO_MIN} pieces: add new work first, then remove this one.",
            code="portfolio_minimum",
        )
    path = image.path
    profile.portfolio.remove(image)
    db.flush()
    audit.record(
        db,
        actor_id=actor.id,
        action="influencer.portfolio_removed",
        entity_type="influencer_profile",
        entity_id=profile.id,
        data={"total": len(profile.portfolio)},
    )
    storage.delete(path)
    return profile


def decide_verification(
    db: Session,
    profile: InfluencerProfile,
    decision: VerificationDecision,
    actor: User,
    ip: str | None,
) -> InfluencerProfile:
    if decision.status == "verified":
        _require_unchanged(profile, decision.review_key)
    if decision.status == "verified" and profile.is_designer:
        if len(profile.portfolio) < PORTFOLIO_MIN:
            raise AppError(
                409,
                "missing_portfolio",
                f"This designer needs at least {PORTFOLIO_MIN} pieces in their portfolio.",
            )
    elif decision.status == "verified":
        if profile.insights_screenshot_path is None:
            raise AppError(
                409, "missing_insights", "This influencer hasn't uploaded an insights screenshot."
            )
        if not (profile.city_shares or profile.locality_shares or profile.age_shares):
            raise AppError(409, "missing_audience", "This influencer hasn't added audience data.")
    old = profile.verification_status
    profile.verification_status = VerificationStatus(decision.status)
    profile.verification_note = decision.note
    profile.verified_at = clock.now() if decision.status == "verified" else None
    if decision.status == "verified":
        profile.approved_numbers = _numbers(profile)
    audit.record(
        db,
        actor_id=actor.id,
        action=f"influencer.{decision.status}",
        entity_type="influencer_profile",
        entity_id=profile.id,
        data={"old": old.value, "new": decision.status, "note": decision.note},
        ip=ip,
    )
    if decision.status == "verified":
        notifications.notify(
            db,
            profile.user_id,
            "verification_approved",
            "You're verified on NextBanyan",
            "Brands can now offer you design work in their launch campaigns."
            if profile.is_designer
            else "Businesses can now find you and send you proposals.",
            "/app/profile",
        )
    else:
        notifications.notify(
            db,
            profile.user_id,
            "verification_rejected",
            "Your verification needs changes",
            decision.note or "",
            "/app/profile",
        )
    return profile


def admin_list(
    db: Session,
    params: PageParams,
    status: VerificationStatus | None,
    q: str | None,
    submitted_only: bool,
) -> tuple[list[AdminInfluencerListItem], int]:
    stmt = select(InfluencerProfile, User.email).join(User, User.id == InfluencerProfile.user_id)
    if status is not None:
        stmt = stmt.where(InfluencerProfile.verification_status == status)
    if submitted_only:
        stmt = stmt.where(InfluencerProfile.submitted_at.is_not(None))
    if q:
        like = f"%{q.strip().lstrip('@')}%"
        stmt = stmt.where(
            or_(
                InfluencerProfile.handle.ilike(like),
                InfluencerProfile.display_name.ilike(like),
                User.email.ilike(like),
            )
        )
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    order = (
        InfluencerProfile.submitted_at.asc().nulls_last()
        if status == VerificationStatus.pending
        else InfluencerProfile.created_at.desc()
    )
    rows = db.execute(stmt.order_by(order).limit(params.page_size).offset(params.offset)).all()
    items = [
        AdminInfluencerListItem(
            id=p.id,
            display_name=p.display_name,
            handle=p.handle,
            platform=p.platform,
            account_type=p.account_type,
            ownership_verified=p.ownership_verified_at is not None,
            follower_count=p.follower_count,
            niches=list(p.niches),
            verification_status=p.verification_status,
            submitted_at=p.submitted_at,
            created_at=p.created_at,
            user_email=email,
        )
        for p, email in rows
    ]
    return items, total
