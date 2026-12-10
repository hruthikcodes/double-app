"""Direct-to-database builders for tests (faster than going through the API)."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.models import (
    AudienceAgeShare,
    AudienceCityShare,
    AudienceLocalityShare,
    Branch,
    Business,
    City,
    InfluencerProfile,
    Locality,
    User,
)
from app.models.enums import AgeBracket, BusinessCategory, Platform, VerificationStatus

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
