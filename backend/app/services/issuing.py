"""When can an offer issue new codes? (BRIEF §7.4 auto-pause rules + §7.5 "offer has ended")."""

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import clock
from app.models import Campaign, Deal, OfferCode, Redemption
from app.models.enums import (
    BusinessStatus,
    CampaignStatus,
    CodeStatus,
    DealStatus,
    RedemptionStatus,
)

# Redemptions that still count toward budgets and limits (refunded/rejected count for nothing).
LIVE_REDEMPTION = (RedemptionStatus.pending, RedemptionStatus.flagged, RedemptionStatus.verified)

REASON_MESSAGES = {
    "business_suspended": "This offer is paused.",
    "not_launched": "This offer hasn't started yet.",
    "not_started": "This offer hasn't started yet.",
    "paused": "This offer is paused right now.",
    "ended": "This offer has ended.",
    "budget_reached": "This offer has ended: it reached its budget.",
    "max_redemptions": "This offer has ended: all codes have been claimed.",
    "deal_not_active": "This offer has ended.",
    "deal_budget_reached": "This offer has ended: it reached its budget.",
}


def committed_commission(db: Session, *, campaign_id: object = None, deal_id: object = None) -> int:
    stmt = select(func.coalesce(func.sum(Redemption.commission_paise), 0)).where(
        Redemption.status.in_(LIVE_REDEMPTION)
    )
    if campaign_id is not None:
        stmt = stmt.where(Redemption.campaign_id == campaign_id)
    if deal_id is not None:
        stmt = stmt.where(Redemption.deal_id == deal_id)
    return int(db.scalar(stmt) or 0)


def slots_used(db: Session, campaign: Campaign, now: datetime) -> int:
    """Live redemptions + codes still outstanding, so max_redemptions is never exceeded."""
    redemptions = db.scalar(
        select(func.count())
        .select_from(Redemption)
        .where(Redemption.campaign_id == campaign.id, Redemption.status.in_(LIVE_REDEMPTION))
    )
    outstanding = db.scalar(
        select(func.count())
        .select_from(OfferCode)
        .join(Deal, Deal.id == OfferCode.deal_id)
        .where(
            Deal.campaign_id == campaign.id,
            OfferCode.status == CodeStatus.issued,
            OfferCode.expires_at > now,
        )
    )
    return int(redemptions or 0) + int(outstanding or 0)


def campaign_block_reason(
    db: Session, campaign: Campaign, now: datetime | None = None
) -> str | None:
    now = now or clock.now()
    if campaign.business.status == BusinessStatus.suspended:
        return "business_suspended"
    if campaign.status == CampaignStatus.draft:
        return "not_launched"
    if campaign.status == CampaignStatus.paused:
        return "paused"
    if campaign.status in (CampaignStatus.completed, CampaignStatus.cancelled):
        return "ended"
    if now < campaign.starts_at:
        return "not_started"
    if now >= campaign.ends_at:
        return "ended"
    if committed_commission(db, campaign_id=campaign.id) >= campaign.budget_paise:
        return "budget_reached"
    if campaign.max_redemptions is not None and slots_used(db, campaign, now) >= (
        campaign.max_redemptions
    ):
        return "max_redemptions"
    return None


def deal_block_reason(db: Session, deal: Deal, now: datetime | None = None) -> str | None:
    if deal.status != DealStatus.accepted:
        return "deal_not_active"
    reason = campaign_block_reason(db, deal.campaign, now)
    if reason:
        return reason
    if deal.budget_paise is not None and (
        committed_commission(db, deal_id=deal.id) >= deal.budget_paise
    ):
        return "deal_budget_reached"
    return None
