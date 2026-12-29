"""Find influencers for a campaign, ranked by the transparent score in `core/matching_config.py`,
with a human-readable explanation for every result."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.matching_config import MAX_RESULTS, Signals, performance_score, score
from app.models import (
    Campaign,
    City,
    Deal,
    InfluencerProfile,
    Locality,
    OfferCode,
    Redemption,
    User,
)
from app.models.enums import AccountType, DealStatus, RedemptionStatus, VerificationStatus
from app.schemas.campaign import ExistingDeal, MatchBreakdown, MatchResult

AGE_BOUNDS: dict[str, tuple[int, int | None]] = {
    "13-17": (13, 17),
    "18-24": (18, 24),
    "25-34": (25, 34),
    "35-44": (35, 44),
    "45+": (45, None),
}


def age_label(brackets: list[str]) -> str:
    """['18-24', '25-34'] → '18–34'; ['35-44', '45+'] → '35+'; gaps → '13–17 and 25–34'."""
    ordered = sorted({b for b in brackets if b in AGE_BOUNDS}, key=lambda b: AGE_BOUNDS[b][0])
    runs: list[tuple[int, int | None]] = []
    for b in ordered:
        lo, hi = AGE_BOUNDS[b]
        if runs and runs[-1][1] is not None and runs[-1][1] + 1 == lo:
            runs[-1] = (runs[-1][0], hi)
        else:
            runs.append((lo, hi))
    return " and ".join(f"{lo}+" if hi is None else f"{lo}–{hi}" for lo, hi in runs)


def pct(bps: int) -> str:
    return f"{bps / 100:g}%"


def _stats(db: Session, ids: list[uuid.UUID]) -> dict[uuid.UUID, tuple[int, int, int]]:
    """influencer_id → (past campaigns, verified bills, codes issued)."""
    past = dict(
        db.execute(
            select(Deal.influencer_id, func.count(func.distinct(Deal.campaign_id)))
            .where(
                Deal.influencer_id.in_(ids),
                Deal.status.in_([DealStatus.accepted, DealStatus.ended]),
            )
            .group_by(Deal.influencer_id)
        ).all()
    )
    bills = dict(
        db.execute(
            select(Deal.influencer_id, func.count(Redemption.id))
            .join(Redemption, Redemption.deal_id == Deal.id)
            .where(Deal.influencer_id.in_(ids), Redemption.status == RedemptionStatus.verified)
            .group_by(Deal.influencer_id)
        ).all()
    )
    codes = dict(
        db.execute(
            select(Deal.influencer_id, func.count(OfferCode.id))
            .join(OfferCode, OfferCode.deal_id == Deal.id)
            .where(Deal.influencer_id.in_(ids))
            .group_by(Deal.influencer_id)
        ).all()
    )
    return {i: (past.get(i, 0), bills.get(i, 0), codes.get(i, 0)) for i in ids}


def find_matches(
    db: Session,
    campaign: Campaign,
    *,
    niche: str | None = None,
    min_followers: int | None = None,
    has_past_campaigns: bool | None = None,
) -> list[MatchResult]:
    stmt = (
        select(InfluencerProfile)
        .join(User, User.id == InfluencerProfile.user_id)
        .where(
            InfluencerProfile.verification_status == VerificationStatus.verified,
            InfluencerProfile.account_type != AccountType.designer,  # no audience to reach
            User.is_active.is_(True),
        )
    )
    if niche:
        stmt = stmt.where(InfluencerProfile.niches.contains([niche]))
    if min_followers:
        stmt = stmt.where(InfluencerProfile.follower_count >= min_followers)
    profiles = db.scalars(stmt).all()
    if not profiles:
        return []

    stats = _stats(db, [p.id for p in profiles])
    existing: dict[uuid.UUID, Deal] = {}
    for deal in db.scalars(
        select(Deal).where(Deal.campaign_id == campaign.id).order_by(Deal.created_at)
    ):
        existing[deal.influencer_id] = deal  # latest deal per influencer wins

    targets = list(campaign.target_locality_ids)
    target_set = set(targets)
    brackets = set(campaign.target_age_brackets)
    wanted_niches = set(campaign.niches)
    city = db.get(City, campaign.target_city_id)
    city_name = city.name if city else "the city"
    loc_names = {
        loc.id: loc.name for loc in db.scalars(select(Locality).where(Locality.id.in_(targets)))
    }
    ages = age_label(list(brackets))

    results: list[MatchResult] = []
    for p in profiles:
        past, bills, codes = stats[p.id]
        if has_past_campaigns is True and past == 0:
            continue
        if has_past_campaigns is False and past > 0:
            continue
        loc_parts = sorted(
            (
                (s.locality_id, s.share_bps)
                for s in p.locality_shares
                if s.locality_id in target_set
            ),
            key=lambda x: -x[1],
        )
        loc_bps = sum(b for _, b in loc_parts)
        city_bps = sum(s.share_bps for s in p.city_shares if s.city_id == campaign.target_city_id)
        age_bps = sum(s.share_bps for s in p.age_shares if s.bracket.value in brackets)
        overlap = sorted(set(p.niches) & wanted_niches)
        breakdown = score(
            Signals(
                locality_share=loc_bps / 10000,
                city_share=city_bps / 10000,
                age_share=age_bps / 10000,
                niche_match=bool(overlap),
                performance=performance_score(bills, codes),
            )
        )

        reasons: list[str] = []
        if targets:
            shown = [(loc_names.get(lid, "?"), b) for lid, b in loc_parts if b > 0]
            if shown:
                first, *rest = shown
                reasons.append(
                    ", ".join(
                        [f"{pct(first[1])} of followers in {first[0]}"]
                        + [f"{pct(b)} in {n}" for n, b in rest]
                    )
                )
            else:
                reasons.append("No followers listed in your target areas")
        reasons.append(
            f"{pct(city_bps)} in {city_name}" if city_bps else f"None listed in {city_name}"
        )
        if brackets:
            reasons.append(f"{pct(age_bps)} aged {ages}")
        if wanted_niches:
            reasons.append(", ".join(overlap) if overlap else "different topics")
        if past or bills:
            reasons.append(
                f"{past} past campaign{'s' if past != 1 else ''}, "
                f"{bills} verified bill{'s' if bills != 1 else ''}"
            )
        else:
            reasons.append("new to NextBanyan")

        deal = existing.get(p.id)
        results.append(
            MatchResult(
                influencer_id=p.id,
                handle=p.handle,
                display_name=p.display_name,
                platform=p.platform.value,
                follower_count=p.follower_count,
                niches=list(p.niches),
                avatar_url=p.avatar_url,
                score=breakdown.total,
                breakdown=MatchBreakdown(
                    locality=breakdown.locality,
                    city=breakdown.city,
                    age=breakdown.age,
                    niche=breakdown.niche,
                    performance=breakdown.performance,
                ),
                reasons=reasons,
                explanation=" · ".join(reasons),
                locality_share_bps=loc_bps,
                city_share_bps=city_bps,
                age_share_bps=age_bps,
                past_campaigns=past,
                verified_bills=bills,
                existing_deal=ExistingDeal(id=deal.id, status=deal.status) if deal else None,
            )
        )
    results.sort(key=lambda r: (-r.score, -r.locality_share_bps, -r.follower_count, r.handle))
    return results[:MAX_RESULTS]
