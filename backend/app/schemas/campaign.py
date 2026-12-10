import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, Field, StringConstraints, model_validator

from app.models.enums import AgeBracket, CampaignStatus, DealStatus, Niche
from app.schemas.geo import CityOut

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=140)]
OfferText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Terms = Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=2000)]
CommissionBps = Annotated[int, Field(ge=1, le=5000)]  # 0.01%–50%
Paise = Annotated[int, Field(ge=0, le=10_000_000_000)]


class CampaignIn(BaseModel):
    business_id: uuid.UUID | None = None  # required for admins (managed campaigns)
    title: Title
    offer_text: OfferText
    terms: Terms = None
    target_city_id: uuid.UUID
    target_locality_ids: list[uuid.UUID] = Field(default_factory=list, max_length=20)
    target_age_brackets: list[AgeBracket] = Field(default_factory=list, max_length=5)
    niches: list[Niche] = Field(default_factory=list, max_length=7)
    default_commission_bps: CommissionBps
    budget_paise: Annotated[int, Field(ge=100, le=10_000_000_000)]
    min_bill_paise: Paise | None = None
    max_redemptions: Annotated[int, Field(ge=1, le=1_000_000)] | None = None
    code_expiry_hours: Annotated[int, Field(ge=1, le=720)] | None = None
    require_phone: bool = False
    refund_window_days: Annotated[int, Field(ge=0, le=30)] | None = None
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    branch_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)
    launch: bool = False  # create as active instead of draft

    @model_validator(mode="after")
    def _dates(self) -> "CampaignIn":
        if self.ends_at <= self.starts_at:
            raise ValueError("The end date must be after the start date.")
        return self


class CampaignUpdate(BaseModel):
    title: Title | None = None
    offer_text: OfferText | None = None
    terms: Terms = None
    target_city_id: uuid.UUID | None = None
    target_locality_ids: list[uuid.UUID] | None = Field(default=None, max_length=20)
    target_age_brackets: list[AgeBracket] | None = Field(default=None, max_length=5)
    niches: list[Niche] | None = Field(default=None, max_length=7)
    default_commission_bps: CommissionBps | None = None
    budget_paise: Annotated[int, Field(ge=100, le=10_000_000_000)] | None = None
    min_bill_paise: Paise | None = None
    max_redemptions: Annotated[int, Field(ge=1, le=1_000_000)] | None = None
    code_expiry_hours: Annotated[int, Field(ge=1, le=720)] | None = None
    require_phone: bool | None = None
    refund_window_days: Annotated[int, Field(ge=0, le=30)] | None = None
    starts_at: AwareDatetime | None = None
    ends_at: AwareDatetime | None = None
    branch_ids: list[uuid.UUID] | None = Field(default=None, min_length=1, max_length=50)


class CampaignAction(BaseModel):
    action: Literal["launch", "pause", "resume", "complete", "cancel"]


class BranchBrief(BaseModel):
    id: uuid.UUID
    name: str
    address: str
    locality_name: str
    is_active: bool


class LocalityBrief(BaseModel):
    id: uuid.UUID
    name: str


class CampaignOut(BaseModel):
    id: uuid.UUID
    business_id: uuid.UUID
    business_name: str
    is_managed: bool
    title: str
    offer_text: str
    terms: str | None
    target_city: CityOut
    target_localities: list[LocalityBrief]
    target_age_brackets: list[str]
    niches: list[str]
    default_commission_bps: int
    budget_paise: int
    min_bill_paise: int | None
    max_redemptions: int | None
    code_expiry_hours: int
    require_phone: bool
    refund_window_days: int
    double_fee_per_bill_paise: int
    double_fee_cap_paise: int | None
    starts_at: datetime
    ends_at: datetime
    status: CampaignStatus
    branches: list[BranchBrief]
    deal_counts: dict[str, int]
    can_issue_codes: bool
    issue_block_reason: str | None
    created_at: datetime
    updated_at: datetime


class CampaignListItem(BaseModel):
    id: uuid.UUID
    business_id: uuid.UUID
    business_name: str
    is_managed: bool
    title: str
    offer_text: str
    status: CampaignStatus
    starts_at: datetime
    ends_at: datetime
    default_commission_bps: int
    budget_paise: int
    accepted_deals: int
    open_proposals: int
    created_at: datetime


class MatchBreakdown(BaseModel):
    locality: float
    city: float
    age: float
    niche: float
    performance: float


class ExistingDeal(BaseModel):
    id: uuid.UUID
    status: DealStatus


class MatchResult(BaseModel):
    influencer_id: uuid.UUID
    handle: str
    display_name: str
    platform: str
    follower_count: int
    niches: list[str]
    avatar_url: str | None
    score: float
    breakdown: MatchBreakdown
    reasons: list[str]
    explanation: str
    locality_share_bps: int
    city_share_bps: int
    age_share_bps: int
    past_campaigns: int
    verified_bills: int
    existing_deal: ExistingDeal | None
