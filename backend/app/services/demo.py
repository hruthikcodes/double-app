"""Demo dataset (BRIEF Phase 7): one admin, Café Mocha with a Chandanagar branch and a cashier, and
five verified Hyderabad food/lifestyle influencers with realistic audience data.

`with_activity` adds a walkthrough on top: a live campaign, deals in several states, codes, bills
(verified, pending, refunded, flagged) and one confirmed payment, so every dashboard has numbers.

Passwords are random and returned once; the CLI prints them and stores them in a chmod-600 file
outside the repository. Addresses use example.com, which never receives mail.
"""

import random
import secrets
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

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
    DealEvent,
    InfluencerPayout,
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
    DealEventType,
    DealStatus,
    Niche,
    Platform,
    PricingPlan,
    RedemptionStatus,
    Role,
    VerificationStatus,
)
from app.services import audit, platform_settings
from app.services.auth import create_user
from app.services.codes import generate_code
from app.services.fees import commission_for
from app.services.redemptions import recompute_campaign_fees
from app.services.seed import seed_reference_data

OWNER_EMAIL = "owner@cafemocha.example.com"


@dataclass(frozen=True)
class DemoLogin:
    role: str
    email: str
    password: str
    who: str


@dataclass
class DemoResult:
    created: bool
    logins: list[DemoLogin] = field(default_factory=list)
    activity: str | None = None


@dataclass(frozen=True)
class DemoInfluencer:
    handle: str
    name: str
    niches: tuple[str, ...]
    followers: int
    bio: str
    cities: dict[str, int]  # basis points
    areas: dict[str, int]
    ages: dict[str, int]


# Shares in basis points (2200 = 22%). @foodieraj has the most Chandanagar followers among the food
# creators, so "Find influencers" for a Chandanagar café ranks them first (BRIEF §12 step 3).
INFLUENCERS: tuple[DemoInfluencer, ...] = (
    DemoInfluencer(
        "foodieraj",
        "Raj · Hyderabad food trails",
        ("food",),
        18400,
        "Budget eats and lunch specials around Chandanagar, Miyapur and Lingampally.",
        {"Hyderabad": 7000, "Secunderabad": 900, "Bengaluru": 400},
        {"Chandanagar": 2200, "Miyapur": 900, "Lingampally": 700, "BHEL": 500, "Kukatpally": 400},
        {"13-17": 400, "18-24": 4200, "25-34": 3300, "35-44": 1500, "45+": 600},
    ),
    DemoInfluencer(
        "hyderabadi_bites",
        "Hyderabadi Bites",
        ("food",),
        41200,
        "Biryani, chai and new cafés across Kukatpally and KPHB.",
        {"Hyderabad": 6800, "Secunderabad": 1200},
        {"Kukatpally": 2400, "KPHB": 900, "Chandanagar": 1100, "Ameerpet": 500},
        {"13-17": 300, "18-24": 3600, "25-34": 3800, "35-44": 1600, "45+": 700},
    ),
    DemoInfluencer(
        "miyapur_munchies",
        "Miyapur Munchies",
        ("food", "family"),
        9800,
        "Family-friendly food spots in Miyapur and nearby.",
        {"Hyderabad": 7500},
        {"Miyapur": 1800, "Chandanagar": 600, "Lingampally": 500, "Kompally": 300},
        {"18-24": 2500, "25-34": 3900, "35-44": 2400, "45+": 900},
    ),
    DemoInfluencer(
        "gachibowli_grams",
        "Gachibowli Grams",
        ("lifestyle", "food"),
        26500,
        "Weekend plans, brunches and gadgets for the Gachibowli crowd.",
        {"Hyderabad": 6400, "Bengaluru": 800},
        {"Gachibowli": 2500, "Madhapur": 1800, "Kondapur": 1200, "Hitech City": 900},
        {"18-24": 3900, "25-34": 4300, "35-44": 1200, "45+": 300},
    ),
    DemoInfluencer(
        "styleby_sana",
        "Style by Sana",
        ("lifestyle", "fashion"),
        33100,
        "Everyday style and salon finds in Banjara and Jubilee Hills.",
        {"Hyderabad": 6100, "Mumbai": 700},
        {"Banjara Hills": 2000, "Jubilee Hills": 1600, "Chandanagar": 1500, "Begumpet": 400},
        {"13-17": 600, "18-24": 4600, "25-34": 3200, "35-44": 1100, "45+": 300},
    ),
)


def demo_exists(db: Session) -> bool:
    return db.scalar(select(User.id).where(User.email == OWNER_EMAIL)) is not None


def _city(db: Session, name: str) -> City:
    city = db.scalar(select(City).where(City.name == name))
    assert city is not None, f"Seed data is missing the city {name}"
    return city


def _area(db: Session, name: str) -> Locality:
    area = db.scalar(
        select(Locality)
        .join(City, City.id == Locality.city_id)
        .where(City.name == "Hyderabad", Locality.name == name)
    )
    assert area is not None, f"Seed data is missing the area {name}"
    return area


def seed_demo(db: Session, *, with_activity: bool = False) -> DemoResult:
    """Create the demo dataset once. Returns created=False (and no logins) if it already exists."""
    if demo_exists(db):
        return DemoResult(created=False)
    seed_reference_data(db)
    now = clock.now()
    logins: list[DemoLogin] = []

    def account(role: Role, email: str, name: str, who: str) -> User:
        password = secrets.token_urlsafe(12)
        user = create_user(db, email=email, password=password, full_name=name, role=role)
        logins.append(DemoLogin(role.value, email, password, who))
        return user

    admin = account(
        Role.admin, "admin@demo.example.com", "NextBanyan Admin (demo)", "NextBanyan team"
    )
    owner = account(Role.business_owner, OWNER_EMAIL, "Meera Rao (demo)", "Café Mocha owner")
    business = Business(
        owner_user_id=owner.id,
        name="Café Mocha",
        category=BusinessCategory.cafe,
        description="Neighbourhood café in Chandanagar: filter coffee, sandwiches, lunch thalis.",
    )
    db.add(business)
    db.flush()
    branch = Branch(
        business_id=business.id,
        name="Café Mocha Chandanagar",
        address="Plot 14, Main Road, Chandanagar, Hyderabad 500050",
        locality_id=_area(db, "Chandanagar").id,
        pricing_plan=PricingPlan.per_bill,
    )
    db.add(branch)
    db.flush()
    staff = account(
        Role.business_staff,
        "staff@cafemocha.example.com",
        "Sam Kumar (demo)",
        "Cashier at Café Mocha Chandanagar",
    )
    db.add(BranchStaff(branch_id=branch.id, user_id=staff.id))

    hyderabad = _city(db, "Hyderabad")
    profiles: dict[str, InfluencerProfile] = {}
    for spec in INFLUENCERS:
        user = account(
            Role.influencer,
            f"{spec.handle.replace('_', '.')}@demo.example.com",
            f"{spec.name} (demo)",
            f"Influencer @{spec.handle}",
        )
        profile = InfluencerProfile(
            user_id=user.id,
            display_name=spec.name,
            handle=spec.handle,
            platform=Platform.instagram,
            profile_url=None,  # demo creators have no real account to link to
            niches=[Niche(n) for n in spec.niches],
            follower_count=spec.followers,
            bio=spec.bio,
            home_city_id=hyderabad.id,
            verification_status=VerificationStatus.verified,
            verification_note="Demo profile",
            submitted_at=now,
            verified_at=now,
        )
        profile.city_shares = [
            AudienceCityShare(city_id=_city(db, n).id, share_bps=b) for n, b in spec.cities.items()
        ]
        profile.locality_shares = [
            AudienceLocalityShare(locality_id=_area(db, n).id, share_bps=b)
            for n, b in spec.areas.items()
        ]
        profile.age_shares = [
            AudienceAgeShare(bracket=AgeBracket(k), share_bps=b) for k, b in spec.ages.items()
        ]
        db.add(profile)
        profiles[spec.handle] = profile
    db.flush()

    activity = None
    if with_activity:
        activity = _activity(db, now, owner, staff, business, branch, profiles)
    audit.record(
        db,
        actor_id=admin.id,
        action="demo.seeded",
        entity_type="system",
        entity_id=None,
        data={"with_activity": with_activity, "accounts": len(logins)},
        ip=None,
    )
    db.commit()
    return DemoResult(created=True, logins=logins, activity=activity)


def _lunchtime(day: datetime, rng: random.Random, now: datetime) -> datetime:
    """A time between 12:00 and 15:30 India time on `day`'s India date, as UTC, never after
    `now` (today's lunch may not have happened yet)."""
    ist = clock.to_ist(day).replace(hour=12, minute=0, second=0, microsecond=0)
    at = (ist + timedelta(minutes=rng.randrange(0, 210))).astimezone(UTC)
    return at if at < now else now - timedelta(minutes=rng.randrange(20, 90))


def _activity(
    db: Session,
    now: datetime,
    owner: User,
    staff: User,
    business: Business,
    branch: Branch,
    profiles: dict[str, InfluencerProfile],
) -> str:
    rng = random.Random(2026)
    campaign = Campaign(
        business_id=business.id,
        created_by_user_id=owner.id,
        title="Lunch rush",
        offer_text="Free filter coffee with any lunch",
        terms="One code per customer. Valid on lunch orders of ₹300 or more, 12–4 pm.",
        target_city_id=_city(db, "Hyderabad").id,
        target_locality_ids=[_area(db, "Chandanagar").id, _area(db, "Miyapur").id],
        target_age_brackets=["18-24", "25-34"],
        niches=["food"],
        default_commission_bps=1000,
        budget_paise=500000,
        min_bill_paise=30000,
        code_expiry_hours=72,
        refund_window_days=3,
        double_fee_per_bill_paise=platform_settings.get(db, "fee_per_bill_paise"),
        double_fee_cap_paise=platform_settings.get(db, "fee_cap_paise"),
        starts_at=now - timedelta(days=22),
        ends_at=now + timedelta(days=30),
        status=CampaignStatus.active,
        branch_ids=[branch.id],
    )
    db.add(campaign)
    db.flush()

    def deal(handle: str, status: DealStatus, bps: int, history: list[DealEventType]) -> Deal:
        profile = profiles[handle]
        d = Deal(
            campaign_id=campaign.id,
            influencer_id=profile.id,
            status=status,
            commission_bps=bps,
            message="Our lunch crowd would love your recommendations!",
            slug=f"cafe-mocha-x-{handle.replace('_', '-')}"
            if status == DealStatus.accepted
            else None,
            accepted_at=now - timedelta(days=21) if status == DealStatus.accepted else None,
        )
        db.add(d)
        db.flush()
        for i, kind in enumerate(history):
            by_influencer = kind in (DealEventType.countered, DealEventType.declined)
            db.add(
                DealEvent(
                    deal_id=d.id,
                    actor_user_id=profile.user_id if by_influencer else owner.id,
                    type=kind,
                    payload={
                        "commission_bps": 1000 if kind == DealEventType.proposed else bps,
                        "budget_paise": None,
                        "message": "12% works better for me." if by_influencer else None,
                    },
                    created_at=now - timedelta(days=22, hours=-i * 5),
                )
            )
        return d

    accepted = DealStatus.accepted
    raj = deal(
        "foodieraj",
        accepted,
        1200,
        [DealEventType.proposed, DealEventType.countered, DealEventType.accepted],
    )
    bites = deal(
        "hyderabadi_bites", accepted, 1000, [DealEventType.proposed, DealEventType.accepted]
    )
    deal("miyapur_munchies", DealStatus.proposed, 1000, [DealEventType.proposed])

    bill_no = 1000

    def bill(
        d: Deal,
        days_ago: float,
        amount: int,
        status: RedemptionStatus,
        flags: list[str] | None = None,
    ) -> None:
        nonlocal bill_no
        bill_no += 1
        at = _lunchtime(now - timedelta(days=days_ago), rng, now)
        issued = at - timedelta(minutes=rng.randrange(25, 600))
        if flags and "fast_redeem" in flags:
            issued = at - timedelta(seconds=40)
        code = OfferCode(
            deal_id=d.id,
            code=generate_code(),
            status=CodeStatus.redeemed,
            issued_at=issued,
            expires_at=issued + timedelta(hours=72),
            redeemed_at=at,
        )
        db.add(code)
        db.flush()
        db.add(
            Redemption(
                code_id=code.id,
                deal_id=d.id,
                campaign_id=campaign.id,
                branch_id=branch.id,
                redeemed_by_user_id=staff.id,
                bill_number=f"B-{bill_no}",
                bill_amount_paise=amount,
                commission_bps=d.commission_bps,
                commission_paise=commission_for(amount, d.commission_bps),
                double_fee_paise=0,
                pricing_plan=branch.pricing_plan,
                status=status,
                flag_reasons=flags or [],
                created_at=at,
                verified_at=at + timedelta(days=3, hours=1)
                if status == RedemptionStatus.verified
                else None,
                refunded_at=at + timedelta(hours=2)
                if status == RedemptionStatus.refunded
                else None,
                notes="Customer returned the order"
                if status == RedemptionStatus.refunded
                else None,
            )
        )

    def amount() -> int:
        return rng.randrange(320, 980) * 100

    verified, pending = RedemptionStatus.verified, RedemptionStatus.pending
    for days_ago in (20, 19, 17, 16, 15, 13, 12, 11, 9, 8, 7, 6, 5, 4.2):
        bill(raj, days_ago, amount(), verified)
    for days_ago in (2, 1, 0):
        bill(raj, days_ago, amount(), pending)
    bill(raj, 10, 64000, RedemptionStatus.refunded)
    for days_ago in (18, 14, 10, 8, 6, 4.5):
        bill(bites, days_ago, amount(), verified)
    bill(bites, 1, 51000, RedemptionStatus.flagged, ["fast_redeem"])  # waits for an admin

    # Codes customers took but haven't used yet (some expired) — they drive conversion.
    for d, extra in ((raj, 9), (bites, 7)):
        for _ in range(extra):
            issued = now - timedelta(days=rng.randrange(0, 20), minutes=rng.randrange(0, 600))
            expires = issued + timedelta(hours=72)
            db.add(
                OfferCode(
                    deal_id=d.id,
                    code=generate_code(),
                    status=CodeStatus.expired if expires < now else CodeStatus.issued,
                    issued_at=issued,
                    expires_at=expires,
                )
            )
    db.flush()
    recompute_campaign_fees(db, campaign)

    paid_at = now - timedelta(days=3)
    db.add(
        InfluencerPayout(
            business_id=business.id,
            influencer_id=raj.influencer_id,
            period=clock.period_of(paid_at),
            amount_paise=50000,
            reference="UPI 4021 7788 1290",
            paid_at=paid_at,
            recorded_by_user_id=owner.id,
            influencer_confirmed_at=paid_at + timedelta(hours=5),
            note="First week's commission",
        )
    )
    return (
        f"Campaign 'Lunch rush': offer pages /o/{raj.slug} and /o/{bites.slug}, "
        f"1 open proposal, {bill_no - 1000} bills and 1 confirmed payment."
    )
