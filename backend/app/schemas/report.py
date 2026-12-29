import uuid
from datetime import date

from pydantic import BaseModel

from app.models.enums import CampaignStatus, DealStatus
from app.schemas.launch import LaunchEarnings


class Metrics(BaseModel):
    codes_issued: int = 0
    redemptions: int = 0  # pending + flagged + verified (refunded and rejected excluded)
    pending: int = 0  # pending + flagged: not counted in money yet
    verified_bills: int = 0
    refunded: int = 0
    sales_paise: int = 0  # verified bills only
    commission_paise: int = 0  # verified bills only
    double_fee_paise: int = 0  # verified bills only
    cost_per_bill_paise: int | None = None  # (commission + NextBanyan fee) / verified bills
    conversion_bps: int | None = None  # verified bills / codes issued


class CampaignRow(BaseModel):
    campaign_id: uuid.UUID
    title: str
    status: CampaignStatus
    is_managed: bool
    metrics: Metrics


class InfluencerRow(BaseModel):
    influencer_id: uuid.UUID
    handle: str
    display_name: str
    metrics: Metrics
    worth_booking_again: bool = False


class DailyPoint(BaseModel):
    date: date
    verified_bills: int
    sales_paise: int


class BusinessReport(BaseModel):
    business_id: uuid.UUID
    business_name: str
    campaign_id: uuid.UUID | None
    active_campaigns: int
    totals: Metrics
    campaigns: list[CampaignRow]
    influencers: list[InfluencerRow]
    daily: list[DailyPoint]


class InfluencerDealRow(BaseModel):
    deal_id: uuid.UUID
    campaign_id: uuid.UUID
    campaign_title: str
    business_id: uuid.UUID
    business_name: str
    status: DealStatus
    commission_bps: int
    offer_url: str | None
    metrics: Metrics


class BusinessBalance(BaseModel):
    business_id: uuid.UUID
    business_name: str
    earned_paise: int
    paid_paise: int
    confirmed_paise: int
    outstanding_paise: int


class InfluencerReport(BaseModel):
    influencer_id: uuid.UUID
    handle: str
    totals: Metrics
    deals_by_status: dict[str, int]
    deals: list[InfluencerDealRow]
    businesses: list[BusinessBalance]
    earned_paise: int
    paid_paise: int
    outstanding_paise: int
    unconfirmed_payouts: int


class CreatorEarnings(BaseModel):
    """For the team: what a creator earned from businesses, and from us for Launch Campaigns."""

    local: InfluencerReport
    launch: LaunchEarnings


class AdminOverview(BaseModel):
    businesses: int
    active_businesses: int
    influencers: int
    verified_influencers: int
    active_campaigns: int
    verified_bills: int
    gmv_paise: int
    double_revenue_month_paise: int
    month: str
    influencers_waiting: int
    flagged_redemptions: int
    new_leads: int
    refunds_due: int  # online payments we couldn't book
    problems: list[str]  # with the server
    draft_invoices: int
    active_launch_campaigns: int = 0
    launch_actions: int = 0


class PublicRecord(BaseModel):
    campaigns_completed: int
    verified_bills: int
    areas_reached: list[str]
    businesses_worked_with: int
    launch_posts_delivered: int = 0


class PublicInfluencer(BaseModel):
    handle: str
    display_name: str
    avatar_url: str | None
    platform: str
    account_type: str
    languages: list[str]
    profile_url: str | None
    niches: list[str]
    follower_count: int
    bio: str | None
    home_city: str | None
    verified: bool
    id: uuid.UUID
    portfolio: list[uuid.UUID]  # a verified designer's work
    record: PublicRecord


class PublicPricing(BaseModel):
    fee_per_bill_paise: int
    fee_cap_paise: int
