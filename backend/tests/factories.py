"""Direct-to-database builders for tests (faster than going through the API)."""

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.models import (
    AudienceAgeShare,
    AudienceCityShare,
    AudienceLocalityShare,
    Branch,
    BranchStaff,
    Business,
    Campaign,
    City,
    Deal,
    InfluencerProfile,
    Locality,
    OfferCode,
    Redemption,
    User,
)
from app.models.enums import (
    AgeBracket,
    BusinessCategory,
    CampaignStatus,
    CodeStatus,
    DealStatus,
    Platform,
    RedemptionStatus,
    VerificationStatus,
)
from app.services.codes import generate_code
from app.services.fees import commission_for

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


def assign_staff(db: Session, user: User, *branches: Branch) -> User:
    for branch in branches:
        db.add(BranchStaff(branch_id=branch.id, user_id=user.id))
    db.commit()
    return user


def make_code(
    db: Session,
    deal: Deal,
    *,
    issued_at: datetime | None = None,
    hours: int = 72,
    status: CodeStatus = CodeStatus.issued,
    phone_hash: str | None = None,
) -> OfferCode:
    issued = issued_at or clock.now() - timedelta(minutes=5)
    code = OfferCode(
        deal_id=deal.id,
        code=generate_code(),
        status=status,
        issued_at=issued,
        expires_at=issued + timedelta(hours=hours),
        phone_hash=phone_hash,
    )
    db.add(code)
    db.commit()
    return code


def make_redemption(
    db: Session,
    deal: Deal,
    branch: Branch,
    redeemer: User,
    *,
    bill_paise: int = 60000,
    bill_number: str | None = None,
    status: RedemptionStatus = RedemptionStatus.pending,
    created_at: datetime | None = None,
    double_fee_paise: int = 0,
) -> Redemption:
    """A redemption written straight to the DB (fees are settled later by the recompute)."""
    created = created_at or clock.now()
    code = make_code(
        db, deal, issued_at=created - timedelta(minutes=10), status=CodeStatus.redeemed
    )
    redemption = Redemption(
        code_id=code.id,
        deal_id=deal.id,
        campaign_id=deal.campaign_id,
        branch_id=branch.id,
        redeemed_by_user_id=redeemer.id,
        bill_number=bill_number or f"B-{code.code[-6:]}",
        bill_amount_paise=bill_paise,
        commission_bps=deal.commission_bps,
        commission_paise=commission_for(bill_paise, deal.commission_bps),
        double_fee_paise=double_fee_paise,
        pricing_plan=branch.pricing_plan,
        status=status,
        created_at=created,
        verified_at=created if status == RedemptionStatus.verified else None,
    )
    db.add(redemption)
    db.commit()
    return redemption
