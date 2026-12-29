"""Rank pages for a Launch Campaign line, with a plain-language reason for every score.

Weights and maths live in `app/core/launch_matching_config.py`. Reach and engagement come from
confirmed Launch Campaign posts once a page has enough of them, and from what the page reported
before that, so inflated self-reported numbers stop mattering as real results come in.
"""

import statistics
import uuid
from dataclasses import dataclass, field

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.core.launch_matching_config import (
    VERIFIED_REACH_MIN_SAMPLES,
    LaunchBreakdown,
    LaunchSignals,
    designer_score,
    engagement_score,
    price_score,
    reach_score,
    score,
    shares_per_1k,
    track_score,
)
from app.models import (
    City,
    InfluencerProfile,
    LaunchBooking,
    LaunchCampaign,
    LaunchLine,
    User,
)
from app.models.enums import (
    BOOKING_DELIVERED,
    CONTENT_RATING_ORDER,
    AccountType,
    BookingStatus,
    ContentRating,
    LaunchStatus,
    VerificationStatus,
)
from app.schemas.launch import LaunchMatchBreakdown, LaunchMatchOut
from app.services.launch_fees import rupees
from app.services.matching import age_label, pct


def compact(n: int) -> str:
    """52_000 → '52K', 1_500 → '1.5K', 1_200_000 → '1.2M'."""
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}".rstrip("0").rstrip(".") + "M"
    if n >= 10_000:
        return f"{round(n / 1000)}K"
    if n >= 1_000:
        return f"{n / 1000:.1f}".rstrip("0").rstrip(".") + "K"
    return str(n)


def join_words(items: list[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


@dataclass
class PageRecord:
    delivered: int = 0
    dropped: int = 0  # accepted, then cancelled for not delivering
    reaches: list[int] = field(default_factory=list)  # confirmed reach per delivered post
    shares: int = 0
    shares_reach: int = 0


def page_records(db: Session, ids: list[uuid.UUID]) -> dict[uuid.UUID, PageRecord]:
    records = {i: PageRecord() for i in ids}
    if not ids:
        return records
    rows = db.execute(
        select(
            LaunchBooking.influencer_id,
            LaunchBooking.status,
            LaunchBooking.responded_at,
            LaunchBooking.reach,
            LaunchBooking.shares,
            LaunchBooking.metrics_confirmed_at,
            LaunchCampaign.status,
        )
        .join(LaunchCampaign, LaunchCampaign.id == LaunchBooking.campaign_id)
        .where(LaunchBooking.influencer_id.in_(ids))
    )
    for inf_id, status, responded_at, reach, shares, confirmed_at, campaign_status in rows:
        rec = records[inf_id]
        if status in BOOKING_DELIVERED:
            rec.delivered += 1
        elif (
            status == BookingStatus.cancelled
            and responded_at is not None
            and campaign_status != LaunchStatus.cancelled  # not the page's fault
        ):
            rec.dropped += 1
        if confirmed_at is not None and reach:
            rec.reaches.append(reach)
            if shares is not None:
                rec.shares += shares
                rec.shares_reach += reach
    return records


def effective_reach(profile: InfluencerProfile, rec: PageRecord) -> tuple[int | None, bool]:
    """(median reach, confirmed?) — confirmed posts win once there are enough of them."""
    if len(rec.reaches) >= VERIFIED_REACH_MIN_SAMPLES:
        return int(statistics.median(rec.reaches)), True
    return profile.median_reach, False


def effective_shares_per_1k(profile: InfluencerProfile, rec: PageRecord) -> float | None:
    if len(rec.reaches) >= VERIFIED_REACH_MIN_SAMPLES and rec.shares_reach:
        return rec.shares * 1000 / rec.shares_reach
    return shares_per_1k(profile.avg_shares, profile.median_reach)


def target_city_ids(db: Session, campaign: LaunchCampaign) -> set[uuid.UUID] | None:
    """Cities the campaign targets, states expanded. None means nationwide."""
    if not campaign.target_city_ids and not campaign.target_states:
        return None
    ids = set(campaign.target_city_ids)
    if campaign.target_states:
        ids |= set(db.scalars(select(City.id).where(City.state.in_(campaign.target_states))))
    return ids


def area_label(db: Session, campaign: LaunchCampaign) -> str:
    """'Telangana and Andhra Pradesh', 'Hyderabad and Warangal', or a mix."""
    states = list(campaign.target_states)
    cities = (
        db.scalars(select(City).where(City.id.in_(campaign.target_city_ids))).all()
        if campaign.target_city_ids
        else []
    )
    names = states + sorted(c.name for c in cities if c.state not in states)
    return join_words(names) or "India"


def allowed_ratings(max_rating: ContentRating) -> list[str]:
    limit = CONTENT_RATING_ORDER[ContentRating(max_rating).value]
    return [r for r, order in CONTENT_RATING_ORDER.items() if order <= limit]


def eligible_pages(
    languages: list[str], max_rating: ContentRating, account_type: AccountType
) -> Select[tuple[InfluencerProfile]]:
    """Pages that may get this kind of offer: verified, owner confirmed, right type and tone."""
    stmt = (
        select(InfluencerProfile)
        .join(User, User.id == InfluencerProfile.user_id)
        .where(
            InfluencerProfile.verification_status == VerificationStatus.verified,
            InfluencerProfile.ownership_verified_at.is_not(None),
            User.is_active.is_(True),
            InfluencerProfile.account_type == account_type,
            InfluencerProfile.content_rating.in_(allowed_ratings(max_rating)),
        )
    )
    if languages:
        stmt = stmt.where(InfluencerProfile.languages.overlap(list(languages)))
    return stmt


def ineligibility_reason(
    db: Session, campaign: LaunchCampaign, line: LaunchLine, page: InfluencerProfile
) -> str | None:
    """Why a hand-picked page can't get this offer (None when it can)."""
    user = db.get(User, page.user_id)
    if (
        page.verification_status != VerificationStatus.verified
        or user is None
        or not user.is_active
    ):
        return "Not verified on NextBanyan yet."
    if page.ownership_verified_at is None:
        return "Hasn't confirmed they run this page yet."
    if page.account_type != line.account_type:
        return "A different kind of account from this line."
    if campaign.languages and not set(page.languages) & set(campaign.languages):
        return "Doesn't work in the campaign's languages."
    if page.content_rating.value not in allowed_ratings(campaign.max_content_rating):
        return "Their content is edgier than this campaign allows."
    return None


def _record_reason(rec: PageRecord, what: str) -> str:
    if not (rec.delivered or rec.dropped):
        return "new to Launch Campaigns"
    text = f"{rec.delivered} {what}{'s' if rec.delivered != 1 else ''} delivered"
    return text + (f", {rec.dropped} dropped" if rec.dropped else "")


def _price_reason(line: LaunchLine, page: InfluencerProfile) -> str | None:
    if not page.rate_post_paise:
        return None
    above = ", above this offer" if page.rate_post_paise > line.base_paise else ""
    each = " per design" if line.is_design else ""
    return f"usually charges {rupees(page.rate_post_paise)}{each}{above}"


def _match_out(
    p: InfluencerProfile,
    rec: PageRecord,
    breakdown: LaunchBreakdown,
    reasons: list[str],
    booking: LaunchBooking | None,
    *,
    reach: int | None = None,
    reach_verified: bool = False,
    portfolio: list[uuid.UUID] | None = None,
) -> LaunchMatchOut:
    return LaunchMatchOut(
        influencer_id=p.id,
        handle=p.handle,
        display_name=p.display_name,
        account_type=p.account_type,
        follower_count=p.follower_count,
        avatar_url=p.avatar_url,
        languages=list(p.languages),
        content_rating=p.content_rating,
        median_reach=reach,
        reach_verified=reach_verified,
        rate_post_paise=p.rate_post_paise,
        launches_delivered=rec.delivered,
        portfolio=portfolio or [],
        score=breakdown.total,
        breakdown=LaunchMatchBreakdown.model_validate(breakdown, from_attributes=True),
        reasons=reasons,
        explanation=" · ".join(reasons),
        booking_id=booking.id if booking else None,
        booking_status=booking.status if booking else None,
    )


def _rank_designers(
    campaign: LaunchCampaign,
    line: LaunchLine,
    designers: list[InfluencerProfile],
    records: dict[uuid.UUID, PageRecord],
    existing: dict[uuid.UUID, LaunchBooking],
) -> list[LaunchMatchOut]:
    """No audience to score: delivery record, price and portfolio decide."""
    wanted_languages = set(campaign.languages)
    results: list[LaunchMatchOut] = []
    for p in designers:
        rec = records[p.id]
        pieces = [i.id for i in p.portfolio]
        breakdown = designer_score(
            track_score(rec.delivered, rec.dropped),
            price_score(line.base_paise, p.rate_post_paise),
            len(pieces),
        )
        reasons = [_record_reason(rec, "design")]
        reasons.append(f"{len(pieces)} piece{'s' if len(pieces) != 1 else ''} in their portfolio")
        shared = [lang.title() for lang in p.languages if lang in wanted_languages]
        if shared:
            reasons.append(join_words(shared))
        price = _price_reason(line, p)
        if price:
            reasons.append(price)
        results.append(_match_out(p, rec, breakdown, reasons, existing.get(p.id), portfolio=pieces))
    results.sort(key=lambda r: (-r.score, r.handle))
    return results


def rank(
    db: Session,
    campaign: LaunchCampaign,
    line: LaunchLine,
    *,
    include_booked: bool = False,
    limit: int | None = None,
) -> list[LaunchMatchOut]:
    profiles = list(
        db.scalars(
            eligible_pages(list(campaign.languages), campaign.max_content_rating, line.account_type)
        )
    )
    if not profiles:
        return []
    existing = {
        b.influencer_id: b
        for b in db.scalars(select(LaunchBooking).where(LaunchBooking.wave_id == line.wave_id))
    }
    if not include_booked:
        profiles = [p for p in profiles if p.id not in existing]
    records = page_records(db, [p.id for p in profiles])
    if line.is_design:
        designers = _rank_designers(campaign, line, profiles, records, existing)
        return designers[:limit] if limit is not None else designers
    targets = target_city_ids(db, campaign)
    area = area_label(db, campaign)
    brackets = set(campaign.target_age_brackets)
    wanted_languages = set(campaign.languages)

    results: list[LaunchMatchOut] = []
    for p in profiles:
        rec = records[p.id]
        geo_bps = (
            None
            if targets is None
            else sum(s.share_bps for s in p.city_shares if s.city_id in targets)
        )
        age_bps = (
            None
            if not brackets
            else sum(s.share_bps for s in p.age_shares if s.bracket.value in brackets)
        )
        reach, reach_verified = effective_reach(p, rec)
        per_1k = effective_shares_per_1k(p, rec)
        breakdown = score(
            LaunchSignals(
                geo=1.0 if geo_bps is None else geo_bps / 10000,
                age=1.0 if age_bps is None else age_bps / 10000,
                reach=reach_score(reach),
                engagement=engagement_score(per_1k),
                track=track_score(rec.delivered, rec.dropped),
                price=price_score(line.base_paise, p.rate_post_paise),
            )
        )

        reasons: list[str] = []
        if geo_bps is None:
            reasons.append("Nationwide campaign")
        elif geo_bps:
            reasons.append(f"{pct(geo_bps)} of followers in {area}")
        else:
            reasons.append(f"No followers listed in {area}")
        if age_bps is not None:
            reasons.append(f"{pct(age_bps)} aged {age_label(list(brackets))}")
        shared = [lang.title() for lang in p.languages if lang in wanted_languages]
        if shared:
            reasons.append(join_words(shared))
        if reach:
            source = f"confirmed on {len(rec.reaches)} posts" if reach_verified else "self-reported"
            reasons.append(f"median reach {compact(reach)} ({source})")
        else:
            reasons.append("reach not shared yet")
        if per_1k is not None:
            reasons.append(f"{per_1k:.0f} shares per 1K reached")
        price = _price_reason(line, p)
        if price:
            reasons.append(price)
        reasons.append(_record_reason(rec, "launch post"))
        results.append(
            _match_out(
                p,
                rec,
                breakdown,
                reasons,
                existing.get(p.id),
                reach=reach,
                reach_verified=reach_verified,
            )
        )
    results.sort(key=lambda r: (-r.score, -(r.median_reach or 0), r.handle))
    return results[:limit] if limit is not None else results
