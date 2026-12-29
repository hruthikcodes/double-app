"""Launch Campaign demo (`python -m app.cli demo --launch [--with-activity]`).

Adds a fictional film studio (Sunrise Pictures), its PR lead, eight verified Telugu pages (meme,
movie, college and city pages) whose owners are confirmed, and two meme designers with portfolios.
With activity it also adds a live movie campaign whose bookings sit at every step: a design approved
and used by a page, an offer sent, a draft to review, one approved, one posted and waiting for
verification, one verified with clicks coming in, and one completed with bonus and payments.

Like the main demo it is idempotent, uses example.com addresses and random passwords, and dates
everything in the past or the near future. All pages and the film are made up.
"""

import secrets
import struct
import uuid
import zlib
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock, storage
from app.core.security import hmac_hash
from app.models import (
    AudienceAgeShare,
    AudienceCityShare,
    AuditLog,
    Business,
    City,
    InfluencerProfile,
    LaunchBooking,
    LaunchCampaign,
    LaunchClick,
    LaunchLedgerEntry,
    LaunchLine,
    LaunchPayout,
    LaunchSubmission,
    LaunchWave,
    PortfolioImage,
    User,
)
from app.models.enums import (
    AccountType,
    AgeBracket,
    BonusMetric,
    BonusStatus,
    BookingStatus,
    BusinessCategory,
    ContentRating,
    LaunchIndustry,
    LaunchObjective,
    LaunchStatus,
    LedgerKind,
    Niche,
    PayoutKind,
    Platform,
    Role,
    SubmissionStatus,
    VerificationStatus,
)
from app.services import audit, platform_settings
from app.services.auth import create_user
from app.services.demo import DemoLogin, DemoResult
from app.services.influencers import new_ownership_code
from app.services.launch_tracking import new_tracking_code
from app.services.seed import seed_reference_data

BRAND_EMAIL = "pr@sunrisepictures.example.com"


@dataclass(frozen=True)
class DemoPage:
    handle: str
    name: str
    account_type: AccountType
    followers: int
    reach: int
    shares: int
    rate_rupees: int
    cities: dict[str, int]
    ages: dict[str, int]
    languages: tuple[str, ...] = ("telugu",)
    rating: ContentRating = ContentRating.general


YOUNG = {"13-17": 500, "18-24": 5200, "25-34": 2900, "35-44": 900}
PAGES: tuple[DemoPage, ...] = (
    DemoPage(
        "golconda.giggles",
        "Golconda Giggles",
        AccountType.meme_page,
        184_000,
        52_000,
        1_350,
        3_500,
        {"Hyderabad": 6200, "Secunderabad": 900, "Warangal": 600},
        YOUNG,
        ("telugu", "english"),
    ),
    DemoPage(
        "metro.memes.hyd",
        "Metro Memes Hyderabad",
        AccountType.meme_page,
        96_000,
        31_000,
        820,
        3_000,
        {"Hyderabad": 5500, "Warangal": 800},
        YOUNG,
    ),
    DemoPage(
        "vizag.vibes.memes",
        "Vizag Vibes Memes",
        AccountType.meme_page,
        128_000,
        38_000,
        900,
        3_200,
        {"Visakhapatnam": 4500, "Vijayawada": 1500, "Kakinada": 700},
        YOUNG,
    ),
    DemoPage(
        "chai.charcha.memes",
        "Chai Charcha Memes",
        AccountType.meme_page,
        71_000,
        22_000,
        640,
        2_500,
        {"Hyderabad": 4000, "Guntur": 1000, "Vijayawada": 900},
        YOUNG,
        rating=ContentRating.family,
    ),
    DemoPage(
        "tolly.trailers.daily",
        "Tolly Trailers Daily",
        AccountType.movie_page,
        210_000,
        64_000,
        1_100,
        6_000,
        {"Hyderabad": 3500, "Vijayawada": 1500, "Visakhapatnam": 1000},
        {"18-24": 4200, "25-34": 3600, "35-44": 1400},
    ),
    DemoPage(
        "jntu.campus.diaries",
        "JNTU Campus Diaries",
        AccountType.college_page,
        48_000,
        19_000,
        700,
        3_000,
        {"Hyderabad": 7000},
        {"18-24": 8200, "25-34": 1400},
        ("telugu", "english"),
    ),
    DemoPage(
        "hyd.weekend.plans",
        "Hyderabad Weekend Plans",
        AccountType.city_page,
        87_000,
        26_000,
        480,
        4_500,
        {"Hyderabad": 7400, "Secunderabad": 1100},
        {"18-24": 3800, "25-34": 4100, "35-44": 1300},
        ("telugu", "english"),
        ContentRating.family,
    ),
    DemoPage(
        "warangal.wit",
        "Warangal Wit",
        AccountType.meme_page,
        39_000,
        14_000,
        410,
        2_000,
        {"Warangal": 5200, "Karimnagar": 1400, "Hyderabad": 1200},
        YOUNG,
    ),
)


@dataclass(frozen=True)
class DemoDesigner:
    handle: str
    name: str
    rate_rupees: int
    pieces: int
    languages: tuple[str, ...] = ("telugu",)


DESIGNERS: tuple[DemoDesigner, ...] = (
    DemoDesigner("punchline.pixels", "Punchline Pixels", 500, 6, ("telugu", "english")),
    DemoDesigner("dialogue.doodles", "Dialogue Doodles", 700, 4),
)


def demo_png(width: int = 480, height: int = 480, variant: int = 0) -> bytes:
    """A small valid PNG (NextBanyan's colours) standing in for a meme; variants look different."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(kind + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)

    dark = bytes((0x0F, 0x3D, 0x2E))
    lime = bytes((0xC5, 0xF0, 0x5A))
    cream = bytes((0xFA, 0xF8, 0xF3))
    colours = [dark, lime, cream]
    turn = variant % len(colours)
    top, middle, bottom = colours[turn:] + colours[:turn]
    split = 0.62 - 0.12 * (variant % 4)
    rows = []
    for y in range(height):
        colour = top if y < height * split else middle if y < height * (split + 0.16) else bottom
        rows.append(b"\x00" + colour * width)
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(b"".join(rows), 9))
        + chunk(b"IEND", b"")
    )


def launch_demo_exists(db: Session) -> bool:
    return db.scalar(select(User.id).where(User.email == BRAND_EMAIL)) is not None


def seed_launch_demo(db: Session, *, with_activity: bool = False) -> DemoResult:
    if launch_demo_exists(db):
        return DemoResult(created=False)
    seed_reference_data(db)
    now = clock.now()
    logins: list[DemoLogin] = []

    def account(role: Role, email: str, name: str, who: str) -> User:
        password = secrets.token_urlsafe(12)
        user = create_user(db, email=email, password=password, full_name=name, role=role)
        logins.append(DemoLogin(role.value, email, password, who))
        return user

    owner = account(Role.business_owner, BRAND_EMAIL, "Priya Varma (demo)", "Sunrise Pictures PR")
    business = Business(
        owner_user_id=owner.id,
        name="Sunrise Pictures",
        category=BusinessCategory.film,
        description="Telugu film production and distribution (demo studio).",
    )
    db.add(business)
    db.flush()

    cities = {c.name: c for c in db.scalars(select(City))}
    pages: dict[str, InfluencerProfile] = {}
    for spec in PAGES:
        user = account(
            Role.influencer,
            f"{spec.handle.replace('.', '-')}@demo.example.com",
            f"{spec.name} (demo)",
            f"Page @{spec.handle}",
        )
        profile = InfluencerProfile(
            user_id=user.id,
            display_name=spec.name,
            handle=spec.handle,
            platform=Platform.instagram,
            niches=[Niche.comedy.value, Niche.movies.value],
            follower_count=spec.followers,
            bio="Demo page for Launch Campaigns.",
            home_city_id=cities["Hyderabad"].id,
            account_type=spec.account_type,
            languages=list(spec.languages),
            content_rating=spec.rating,
            median_reach=spec.reach,
            avg_shares=spec.shares,
            rate_post_paise=spec.rate_rupees * 100,
            rate_story_paise=spec.rate_rupees * 40,
            payout_upi=f"{spec.handle.split('.')[0]}@okdemo",
            ownership_code=new_ownership_code(db),
            ownership_verified_at=now,
            verification_status=VerificationStatus.verified,
            verification_note="Demo page",
            insights_screenshot_path=None,
            submitted_at=now,
            verified_at=now,
        )
        profile.city_shares = [
            AudienceCityShare(city_id=cities[n].id, share_bps=b) for n, b in spec.cities.items()
        ]
        profile.age_shares = [
            AudienceAgeShare(bracket=AgeBracket(k), share_bps=b) for k, b in spec.ages.items()
        ]
        db.add(profile)
        db.flush()
        pages[spec.handle] = profile

    for maker in DESIGNERS:
        user = account(
            Role.influencer,
            f"{maker.handle.replace('.', '-')}@demo.example.com",
            f"{maker.name} (demo)",
            f"Designer @{maker.handle}",
        )
        profile = InfluencerProfile(
            user_id=user.id,
            display_name=maker.name,
            handle=maker.handle,
            platform=Platform.instagram,
            niches=[Niche.comedy.value, Niche.movies.value],
            follower_count=0,
            account_type=AccountType.designer,
            languages=list(maker.languages),
            content_rating=ContentRating.general,
            rate_post_paise=maker.rate_rupees * 100,
            payout_upi=f"{maker.handle.split('.')[0]}@okdemo",
            ownership_code=new_ownership_code(db),
            ownership_verified_at=now,
            verification_status=VerificationStatus.verified,
            verification_note="Demo designer",
            submitted_at=now,
            verified_at=now,
        )
        db.add(profile)
        db.flush()
        profile.portfolio = [
            PortfolioImage(
                path=storage.save_image(demo_png(variant=i), f"portfolio/{profile.id}"),
                created_at=now + timedelta(seconds=i),
            )
            for i in range(maker.pieces)
        ]
        pages[maker.handle] = profile

    activity = _activity(db, now, owner, business, pages) if with_activity else None
    audit.record(
        db,
        actor_id=owner.id,
        action="demo.launch_seeded",
        entity_type="system",
        entity_id=None,
        data={"with_activity": with_activity, "pages": len(pages)},
    )
    db.commit()
    return DemoResult(created=True, logins=logins, activity=activity)


def _activity(
    db: Session,
    now: datetime,
    owner: User,
    business: Business,
    pages: dict[str, InfluencerProfile],
) -> str:
    """A running movie campaign with bookings at every step."""
    settings = platform_settings.get_all(db)
    release = now - timedelta(days=1)
    campaign = LaunchCampaign(
        business_id=business.id,
        created_by_user_id=owner.id,
        title="Neelambari · Opening weekend",
        industry=LaunchIndustry.movie,
        objective=LaunchObjective.traffic,
        brief=(
            "The group chat that takes three days to pick a showtime. Use the approved release "
            "date, poster and booking link."
        ),
        deliverables=(
            "One original meme and a 24-hour Story with your tracking link. Get draft approval "
            "and label both as ads."
        ),
        dos_and_donts="No spoilers. Only the official poster and trailer stills.",
        destination_url="https://tickets.example.com/neelambari",
        target_states=["Telangana", "Andhra Pradesh"],
        target_age_brackets=["18-24", "25-34"],
        languages=["telugu"],
        max_content_rating=ContentRating.general,
        launch_date=release,
        budget_paise=5_000_000,
        fee_bps=settings["launch_fee_bps"],
        offer_expiry_hours=settings["launch_offer_expiry_hours"],
        bonus_metric=BonusMetric.link_clicks,
        bonus_threshold=100,
        bonus_window_hours=24,
        result_label="valid ticket-link clicks",
        status=LaunchStatus.active,
        declarations_accepted_at=now - timedelta(days=4),
        launched_at=now - timedelta(days=4),
        created_at=now - timedelta(days=5),
    )
    db.add(campaign)
    db.flush()
    wave = LaunchWave(
        campaign_id=campaign.id,
        position=0,
        name="Opening weekend",
        brief="It's out: get people to book a show.",
        publish_from=release - timedelta(days=2),
        publish_until=now + timedelta(days=2),
    )
    db.add(wave)
    db.flush()
    memes = LaunchLine(
        campaign_id=campaign.id,
        wave_id=wave.id,
        account_type=AccountType.meme_page,
        pages_needed=5,
        base_paise=350_000,
        bonus_paise=50_000,
    )
    others = [
        LaunchLine(
            campaign_id=campaign.id,
            wave_id=wave.id,
            account_type=t,
            pages_needed=1,
            base_paise=base,
            bonus_paise=bonus,
        )
        for t, base, bonus in (
            (AccountType.designer, 50_000, 0),
            (AccountType.movie_page, 600_000, 85_000),
            (AccountType.college_page, 300_000, 45_000),
            (AccountType.city_page, 450_000, 65_000),
        )
    ]
    db.add_all([memes, *others])
    db.flush()
    line_for = {memes.account_type: memes, **{line.account_type: line for line in others}}

    def booking(handle: str, status: BookingStatus, offered_hours_ago: float) -> LaunchBooking:
        page = pages[handle]
        line = line_for[page.account_type]
        offered = now - timedelta(hours=offered_hours_ago)
        b = LaunchBooking(
            campaign_id=campaign.id,
            line_id=line.id,
            wave_id=wave.id,
            influencer_id=page.id,
            status=status,
            base_paise=line.base_paise,
            bonus_paise=line.bonus_paise,
            source="match",
            match_score=70.0,
            offer_expires_at=offered + timedelta(hours=24),
            created_at=offered,
        )
        if status not in (BookingStatus.offered, BookingStatus.declined):
            b.responded_at = offered + timedelta(hours=2)
            if not line.is_design:
                b.tracking_code = new_tracking_code(db)
        db.add(b)
        db.flush()
        _log(db, b, "offered", offered, None)
        if b.responded_at:
            _log(db, b, "accepted", b.responded_at, page.user_id)
        return b

    def draft(
        b: LaunchBooking,
        at: datetime,
        status: SubmissionStatus,
        caption: str,
        design: LaunchSubmission | None = None,
    ) -> LaunchSubmission:
        paths = design.media_paths if design else [storage.save_image(demo_png(), f"launch/{b.id}")]
        submission = LaunchSubmission(
            booking_id=b.id,
            version=1,
            caption=caption,
            media_paths=list(paths),
            design_id=design.id if design else None,
            status=status,
            reviewed_by_user_id=owner.id if status != SubmissionStatus.pending else None,
            reviewed_at=at + timedelta(hours=3) if status != SubmissionStatus.pending else None,
            created_at=at,
        )
        db.add(submission)
        db.flush()
        _log(db, b, "draft_submitted", at, pages_by_id[b.influencer_id].user_id)
        if status == SubmissionStatus.approved:
            _log(db, b, "draft_approved", at + timedelta(hours=3), owner.id)
        return submission

    pages_by_id = {p.id: p for p in pages.values()}
    caption = "#ad Group chat: 'which show?' Day 3: still no decision. Book Neelambari now 🎬"

    # 0. A design made before posting started, approved and paid. A page uses it below.
    made = booking("punchline.pixels", BookingStatus.completed, 95)
    design = draft(
        made, now - timedelta(hours=88), SubmissionStatus.approved, "Day 3: still no decision."
    )
    made.delivery_verified_at = made.completed_at = design.reviewed_at
    made.payout_due_at = now - timedelta(hours=37)
    db.add(
        LaunchPayout(
            booking_id=made.id,
            kind=PayoutKind.base,
            amount_paise=50_000,
            reference="UPI-DEMO-DESIGN",
            paid_at=now - timedelta(hours=60),
            recorded_by_user_id=owner.id,
            confirmed_at=now - timedelta(hours=58),
        )
    )

    # 1. Completed: posted two days ago, 140 valid clicks, bonus earned, everything paid.
    done = booking("golconda.giggles", BookingStatus.completed, 96)
    draft(done, now - timedelta(hours=90), SubmissionStatus.approved, caption)
    _post(db, done, now - timedelta(hours=52), pages_by_id)
    done.delivery_verified_at = now - timedelta(hours=50)
    done.payout_due_at = done.delivery_verified_at + timedelta(hours=48)
    done.views, done.reach, done.shares, done.likes = 88_000, 61_000, 2_100, 9_400
    done.metrics_submitted_at = now - timedelta(hours=26)
    done.metrics_confirmed_at = now - timedelta(hours=24)
    done.bonus_status = BonusStatus.earned
    done.bonus_decided_at = now - timedelta(hours=27)
    done.bonus_due_at = done.bonus_decided_at + timedelta(hours=48)
    done.completed_at = done.bonus_decided_at
    _clicks(db, done, 140, start=now - timedelta(hours=52), hours=20)
    for kind, amount, hours in ((PayoutKind.base, 350_000, 40), (PayoutKind.bonus, 50_000, 20)):
        db.add(
            LaunchPayout(
                booking_id=done.id,
                kind=kind,
                amount_paise=amount,
                reference=f"UPI-DEMO-{kind.value.upper()}",
                paid_at=now - timedelta(hours=hours),
                recorded_by_user_id=owner.id,
                confirmed_at=now - timedelta(hours=hours - 2),
            )
        )
    _log(db, done, "delivery_verified", done.delivery_verified_at, None)
    _log(db, done, "bonus_earned", done.bonus_decided_at, None)

    # 2. Verified, clicks still coming in (bonus window open), base paid but not confirmed.
    live = booking("metro.memes.hyd", BookingStatus.verified, 80)
    draft(live, now - timedelta(hours=70), SubmissionStatus.approved, caption)
    _post(db, live, now - timedelta(hours=10), pages_by_id)
    live.delivery_verified_at = now - timedelta(hours=8)
    live.payout_due_at = live.delivery_verified_at + timedelta(hours=48)
    live.bonus_status = BonusStatus.pending
    _clicks(db, live, 64, start=now - timedelta(hours=10), hours=9)
    db.add(
        LaunchPayout(
            booking_id=live.id,
            kind=PayoutKind.base,
            amount_paise=350_000,
            reference="UPI-DEMO-2",
            paid_at=now - timedelta(hours=2),
            recorded_by_user_id=owner.id,
        )
    )
    _log(db, live, "delivery_verified", live.delivery_verified_at, None)

    # 3. Posted, waiting for the NextBanyan team to verify.
    posted = booking("vizag.vibes.memes", BookingStatus.published, 70)
    draft(posted, now - timedelta(hours=60), SubmissionStatus.approved, caption)
    _post(db, posted, now - timedelta(hours=3), pages_by_id)
    _clicks(db, posted, 12, start=now - timedelta(hours=3), hours=2)

    # 4. Approved, posting later in the window, with the designer's meme.
    approved = booking("chai.charcha.memes", BookingStatus.approved, 60)
    draft(approved, now - timedelta(hours=40), SubmissionStatus.approved, caption, design)

    # 5. Draft waiting for the brand.
    review = booking("tolly.trailers.daily", BookingStatus.submitted, 50)
    draft(review, now - timedelta(hours=4), SubmissionStatus.pending, caption)

    # 6. Offer waiting for an answer; 7. declined (the slot went to another page).
    booking("jntu.campus.diaries", BookingStatus.offered, 3)
    declined = booking("warangal.wit", BookingStatus.declined, 40)
    declined.responded_at = now - timedelta(hours=38)
    declined.decline_reason = "Booked with another release that weekend."
    _log(db, declined, "declined", declined.responded_at, pages["warangal.wit"].user_id)

    db.add(
        LaunchLedgerEntry(
            campaign_id=campaign.id,
            kind=LedgerKind.funding,
            amount_paise=2_500_000,
            reference="NEFT-DEMO-001",
            received_at=now - timedelta(days=4),
            recorded_by_user_id=owner.id,
            note="Advance (demo)",
        )
    )
    db.flush()
    return (
        "Launch demo: “Neelambari · Opening weekend” is live with bookings at every step "
        "(log in as the Sunrise Pictures PR lead or any demo page)."
    )


def _post(
    db: Session, b: LaunchBooking, at: datetime, pages: dict[uuid.UUID, InfluencerProfile]
) -> None:
    b.post_url = f"https://www.instagram.com/p/DEMO{str(b.id)[:6]}/"
    b.published_at = at
    _log(db, b, "published", at, pages[b.influencer_id].user_id)


def _clicks(db: Session, b: LaunchBooking, n: int, *, start: datetime, hours: int) -> None:
    for i in range(n):
        at = start + timedelta(minutes=(i * hours * 60) // max(n, 1) + 1)
        db.add(
            LaunchClick(
                booking_id=b.id,
                valid=True,
                visitor_hash=hmac_hash(f"demo-{b.id}-{i}", "launch_visitor"),
                ip_hash=hmac_hash(f"10.0.{i % 250}.{i // 250}", "launch_ip"),
                ua_hash=hmac_hash("demo-ua", "launch_ua"),
                created_at=at,
            )
        )


def _log(db: Session, b: LaunchBooking, action: str, at: datetime, actor: uuid.UUID | None) -> None:
    db.add(
        AuditLog(
            actor_user_id=actor,
            action=f"launch_booking.{action}",
            entity_type="launch_booking",
            entity_id=str(b.id),
            data={"status": b.status.value, "demo": True},
            created_at=at,
        )
    )
