import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.models.enums import CampaignStatus, DealEventType, DealStatus
from app.schemas.campaign import CommissionBps

Message = Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=1000)]
OptionalBudget = Annotated[int, Field(ge=100, le=10_000_000_000)] | None


class ProposeIn(BaseModel):
    influencer_id: uuid.UUID
    commission_bps: CommissionBps | None = None  # defaults to the campaign's commission
    budget_paise: OptionalBudget = None
    message: Message = None


class CounterIn(BaseModel):
    commission_bps: CommissionBps | None = None
    budget_paise: OptionalBudget = None
    message: Message = None

    @model_validator(mode="after")
    def _something_changes(self) -> "CounterIn":
        if self.commission_bps is None and self.budget_paise is None:
            raise ValueError("Change the commission or the budget to send a counter-offer.")
        return self


class DealActionIn(BaseModel):
    message: Message = None


class DealCampaignBrief(BaseModel):
    id: uuid.UUID
    title: str
    offer_text: str
    terms: str | None
    business_id: uuid.UUID
    business_name: str
    status: CampaignStatus
    is_managed: bool
    starts_at: datetime
    ends_at: datetime
    default_commission_bps: int
    budget_paise: int
    branch_areas: list[str]


class DealInfluencerBrief(BaseModel):
    id: uuid.UUID
    handle: str
    display_name: str
    follower_count: int
    avatar_url: str | None
    niches: list[str]


class DealEventOut(BaseModel):
    id: uuid.UUID
    type: DealEventType
    actor_name: str | None
    actor_side: Literal["business", "influencer", "admin", "system"]
    payload: dict[str, Any]
    created_at: datetime


class DealOut(BaseModel):
    id: uuid.UUID
    status: DealStatus
    commission_bps: int
    budget_paise: int | None
    message: str | None
    slug: str | None
    offer_url: str | None
    accepted_at: datetime | None
    ended_at: datetime | None
    awaiting: Literal["business", "influencer"] | None
    campaign: DealCampaignBrief
    influencer: DealInfluencerBrief
    created_at: datetime
    updated_at: datetime


class DealDetail(DealOut):
    events: list[DealEventOut]
