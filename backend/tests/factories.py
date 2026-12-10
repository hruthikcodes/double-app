"""Direct-to-database builders for tests (faster than going through the API)."""

from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.models import (
    AudienceAgeShare,
    AudienceCityShare,
    AudienceLocalityShare,
    Branch,
    Business,
    Campaign,
    City,
    Deal,
    InfluencerProfile,
    Locality,
    User,
)
from app.models.enums import (
    AgeBracket,
    BusinessCategory,
    CampaignStatus,
    DealStatus,
    Platform,
    VerificationStatus,
)

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def city(db: Session, name: str = "Hyderabad") -> City:
    found = db.scalar(select(City).where(City.name == name))
    assert found is not None, name
    return found


def locality(db: Session, name: str) -> Locality:
    found = db.scalar(select(Locality).where(Locality.name == name))
    assert found is not None, name
    return found


def make_business(
    db: Session,
    owner: User,
    name: str = "Café Mocha",
    branch_area: str = "Chandanagar",
) -> tuple[Business, Branch]:
    business = Business(owner_user_id=owner.id, name=name, category=BusinessCategory.cafe)
    db.add(business)
    db.flush()
    branch = Branch(
        business_id=business.id,
        name=f"{name} {branch_area}",
        address=f"Main Road, {branch_area}",
        locality_id=locality(db, branch_area).id,
    )
    db.add(branch)
    db.commit()
    return business, branch


def make_influencer(
    db: Session,
    user: User,
    handle: str,
    *,
    niches: tuple[str, ...] = ("food",),
    follower_count: int = 20000,
    cities: dict[str, int] | None = None,
    localities: dict[str, int] | None = None,
    ages: dict[str, int] | None = None,
    verified: bool = True,
) -> InfluencerProfile:
    profile = InfluencerProfile(
        user_id=user.id,
        display_name=handle.title(),
        handle=handle,
        platform=Platform.instagram,
        niches=list(niches),
        follower_count=follower_count,
        home_city_id=city(db).id,
        verification_status=VerificationStatus.verified if verified else VerificationStatus.pending,
        verified_at=clock.now() if verified else None,
        insights_screenshot_path="insights/test.png" if verified else None,
        submitted_at=clock.now() if verified else None,
    )
    cities = {"Hyderabad": 6400} if cities is None else cities
    localities = {"Chandanagar": 1800, "Miyapur": 600} if localities is None else localities
    ages = {"18-24": 4000, "25-34": 3100, "35-44": 1500} if ages is None else ages
    profile.city_shares = [
        AudienceCityShare(city_id=city(db, n).id, share_bps=b) for n, b in cities.items()
    ]
    profile.locality_shares = [
        AudienceLocalityShare(locality_id=locality(db, n).id, share_bps=b)
        for n, b in localities.items()
    ]
    profile.age_shares = [
        AudienceAgeShare(bracket=AgeBracket(k), share_bps=b) for k, b in ages.items()
    ]
    db.add(profile)
    db.commit()
    return profile


def campaign_payload(db: Session, branch_ids: list[Any], **overrides: Any) -> dict[str, Any]:
    """JSON body for POST /campaigns — the §12 "Free coffee with lunch" campaign by default."""
    now = clock.now()
    body: dict[str, Any] = {
        "title": "Lunch rush",
        "offer_text": "Free coffee with lunch",
        "terms": "One per customer. Dine-in only.",
        "target_city_id": str(city(db).id),
        "target_locality_ids": [
            str(locality(db, "Chandanagar").id),
            str(locality(db, "Miyapur").id),
        ],
        "target_age_brackets": ["18-24", "25-34"],
        "niches": ["food"],
        "default_commission_bps": 1000,
        "budget_paise": 500000,
        "starts_at": (now - timedelta(hours=1)).isoformat(),
        "ends_at": (now + timedelta(days=30)).isoformat(),
        "branch_ids": [str(b) for b in branch_ids],
    }
    body.update(overrides)
    return body


def make_campaign(
    db: Session,
    business: Business,
    branches: list[Branch],
    creator: User,
    **overrides: Any,
) -> Campaign:
    now = clock.now()
    values: dict[str, Any] = {
        "business_id": business.id,
        "created_by_user_id": creator.id,
        "title": "Lunch rush",
        "offer_text": "Free coffee with lunch",
        "target_city_id": city(db).id,
        "target_locality_ids": [locality(db, "Chandanagar").id, locality(db, "Miyapur").id],
        "target_age_brackets": ["18-24", "25-34"],
        "niches": ["food"],
        "default_commission_bps": 1000,
        "budget_paise": 500000,
        "code_expiry_hours": 72,
        "refund_window_days": 3,
        "double_fee_per_bill_paise": 3000,
        "double_fee_cap_paise": 150000,
        "starts_at": now - timedelta(hours=1),
        "ends_at": now + timedelta(days=30),
        "status": CampaignStatus.active,
        "branch_ids": [b.id for b in branches],
    }
    values.update(overrides)
    campaign = Campaign(**values)
    db.add(campaign)
    db.commit()
    return campaign


def make_deal(
    db: Session,
    campaign: Campaign,
    influencer: InfluencerProfile,
    *,
    status: DealStatus = DealStatus.accepted,
    commission_bps: int | None = None,
    budget_paise: int | None = None,
    slug: str | None = None,
) -> Deal:
    deal = Deal(
        campaign_id=campaign.id,
        influencer_id=influencer.id,
        status=status,
        commission_bps=commission_bps or campaign.default_commission_bps,
        budget_paise=budget_paise,
        slug=slug or (f"deal-{influencer.handle}" if status == DealStatus.accepted else None),
        accepted_at=clock.now() if status == DealStatus.accepted else None,
    )
    db.add(deal)
    db.commit()
    return deal
