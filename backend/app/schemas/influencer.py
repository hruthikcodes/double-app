import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, StringConstraints, model_validator

from app.core.validators import normalize_handle, normalize_upi
from app.models.enums import (
    AccountType,
    AgeBracket,
    ContentRating,
    Language,
    Niche,
    Platform,
    VerificationStatus,
)
from app.schemas.business import Url
from app.schemas.common import ORMModel
from app.schemas.geo import CityOut

Handle = Annotated[str, AfterValidator(normalize_handle)]
DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Bio = Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=1000)]
ShareBps = Annotated[int, Field(ge=0, le=10000)]
Niches = Annotated[list[Niche], Field(min_length=1, max_length=4)]
Languages = Annotated[list[Language], Field(max_length=5)]
Count = Annotated[int, Field(ge=0, le=500_000_000)]
RatePaise = Annotated[int, Field(ge=0, le=1_000_000_000)]  # up to ₹1 crore
Upi = Annotated[str | None, Field(max_length=100), AfterValidator(normalize_upi)]


class InfluencerProfileIn(BaseModel):
    display_name: DisplayName
    handle: Handle
    platform: Platform
    profile_url: Url = None
    niches: Niches
    follower_count: Annotated[int, Field(ge=0, le=500_000_000)]
    bio: Bio = None
    avatar_url: Url = None
    home_city_id: uuid.UUID | None = None
    account_type: AccountType = AccountType.influencer
    languages: Languages = Field(default_factory=list)
    content_rating: ContentRating = ContentRating.general
    median_reach: Count | None = None
    avg_shares: Count | None = None
    rate_post_paise: RatePaise | None = None
    rate_story_paise: RatePaise | None = None
    rate_reel_paise: RatePaise | None = None
    payout_upi: Upi = None


class InfluencerProfileUpdate(BaseModel):
    display_name: DisplayName | None = None
    handle: Handle | None = None
    platform: Platform | None = None
    profile_url: Url = None
    niches: Niches | None = None
    follower_count: Annotated[int, Field(ge=0, le=500_000_000)] | None = None
    bio: Bio = None
    avatar_url: Url = None
    home_city_id: uuid.UUID | None = None
    account_type: AccountType | None = None
    languages: Languages | None = None
    content_rating: ContentRating | None = None
    median_reach: Count | None = None
    avg_shares: Count | None = None
    rate_post_paise: RatePaise | None = None
    rate_story_paise: RatePaise | None = None
    rate_reel_paise: RatePaise | None = None
    payout_upi: Upi = None


class CityShareIn(BaseModel):
    city_id: uuid.UUID
    share_bps: ShareBps


class LocalityShareIn(BaseModel):
    locality_id: uuid.UUID
    share_bps: ShareBps


class AgeShareIn(BaseModel):
    bracket: AgeBracket
    share_bps: ShareBps


def _check_group(name: str, keys: list[object], shares: list[int]) -> None:
    if len(set(keys)) != len(keys):
        raise ValueError(f"Each {name} can only be listed once.")
    if sum(shares) > 10000:
        raise ValueError(f"{name.capitalize()} shares add up to {sum(shares) / 100:g}%; max 100%.")


class AudienceIn(BaseModel):
    cities: list[CityShareIn] = Field(default_factory=list, max_length=50)
    localities: list[LocalityShareIn] = Field(default_factory=list, max_length=100)
    ages: list[AgeShareIn] = Field(default_factory=list, max_length=5)

    @model_validator(mode="after")
    def _sums(self) -> "AudienceIn":
        _check_group("city", [c.city_id for c in self.cities], [c.share_bps for c in self.cities])
        _check_group(
            "area",
            [loc.locality_id for loc in self.localities],
            [loc.share_bps for loc in self.localities],
        )
        _check_group(
            "age bracket", [a.bracket for a in self.ages], [a.share_bps for a in self.ages]
        )
        return self


class CityShareOut(BaseModel):
    city_id: uuid.UUID
    city_name: str
    share_bps: int


class LocalityShareOut(BaseModel):
    locality_id: uuid.UUID
    locality_name: str
    city_id: uuid.UUID
    city_name: str
    share_bps: int


class AgeShareOut(BaseModel):
    bracket: AgeBracket
    share_bps: int


class AudienceOut(BaseModel):
    cities: list[CityShareOut]
    localities: list[LocalityShareOut]
    ages: list[AgeShareOut]


class PortfolioImageOut(ORMModel):
    id: uuid.UUID
    created_at: datetime


class InstagramOut(BaseModel):
    available: bool  # can be connected
    username: str | None  # connected as
    synced_at: datetime | None
    needs_login: bool  # access ended; they have to connect again


class InstagramLoginIn(BaseModel):
    code: Annotated[str, Field(min_length=1, max_length=1000)]
    state: Annotated[str, Field(min_length=1, max_length=1000)]


class LoginPage(BaseModel):
    url: str  # on instagram.com


class InfluencerProfileOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    display_name: str
    handle: str
    platform: Platform
    profile_url: str | None
    niches: list[str]
    follower_count: int
    bio: str | None
    avatar_url: str | None
    home_city: CityOut | None
    account_type: AccountType
    languages: list[str]
    content_rating: ContentRating
    median_reach: int | None
    avg_shares: int | None
    rate_post_paise: int | None
    rate_story_paise: int | None
    rate_reel_paise: int | None
    payout_upi: str | None
    ownership_code: str | None
    ownership_verified_at: datetime | None
    verification_status: VerificationStatus
    verification_note: str | None
    has_insights: bool
    submitted_at: datetime | None
    verified_at: datetime | None
    created_at: datetime
    audience: AudienceOut
    portfolio: list[PortfolioImageOut]  # designers only
    instagram: InstagramOut


class AdminInfluencerOut(InfluencerProfileOut):
    user_email: str
    user_full_name: str
    review_key: str  # goes back with an approval, to show what was on screen


ReviewKey = Annotated[str | None, Field(max_length=32)]


class AdminInfluencerListItem(ORMModel):
    id: uuid.UUID
    display_name: str
    handle: str
    platform: Platform
    account_type: AccountType
    ownership_verified: bool
    follower_count: int
    niches: list[str]
    verification_status: VerificationStatus
    submitted_at: datetime | None
    created_at: datetime
    user_email: str


class VerificationDecision(BaseModel):
    status: Literal["verified", "rejected"]
    note: Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=1000)] = None
    review_key: ReviewKey = None  # needed to approve

    @model_validator(mode="after")
    def _note_when_rejecting(self) -> "VerificationDecision":
        if self.status == "rejected" and not self.note:
            raise ValueError("Add a note explaining what the influencer should fix.")
        return self


class OwnershipDecision(BaseModel):
    verified: bool
    review_key: ReviewKey = None  # needed to confirm


class HandleAvailability(BaseModel):
    handle: str
    available: bool
