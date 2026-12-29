import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import select

from app.api.deps import DbSession, OwnerOrAdmin, client_ip
from app.models import Deal
from app.models.enums import CampaignStatus, Niche
from app.schemas.campaign import (
    CampaignAction,
    CampaignIn,
    CampaignListItem,
    CampaignOut,
    CampaignUpdate,
    MatchResult,
)
from app.schemas.common import Page, PageParams, page_params
from app.schemas.deal import DealOut, ProposeIn
from app.services import access, matching
from app.services import campaigns as svc
from app.services import deals as deal_svc

router = APIRouter(prefix="/campaigns", tags=["campaigns"])


@router.post("", response_model=CampaignOut, status_code=status.HTTP_201_CREATED)
def create_campaign(
    body: CampaignIn, request: Request, user: OwnerOrAdmin, db: DbSession
) -> CampaignOut:
    campaign = svc.create_campaign(db, user, body, client_ip(request))
    db.commit()
    return svc.campaign_out(db, campaign)


@router.get("", response_model=Page[CampaignListItem])
def list_campaigns(
    user: OwnerOrAdmin,
    db: DbSession,
    params: PageParams = Depends(page_params),
    status: CampaignStatus | None = None,
    business_id: uuid.UUID | None = None,
    q: str | None = Query(None, max_length=100),
    managed: bool | None = None,
) -> Page[CampaignListItem]:
    items, total = svc.list_campaigns(db, user, params, status, business_id, q, managed)
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


@router.get("/{campaign_id}", response_model=CampaignOut)
def get_campaign(campaign_id: uuid.UUID, user: OwnerOrAdmin, db: DbSession) -> CampaignOut:
    return svc.campaign_out(db, access.campaign_for(db, user, campaign_id))


@router.patch("/{campaign_id}", response_model=CampaignOut)
def update_campaign(
    campaign_id: uuid.UUID,
    body: CampaignUpdate,
    request: Request,
    user: OwnerOrAdmin,
    db: DbSession,
) -> CampaignOut:
    campaign = access.campaign_for(db, user, campaign_id, lock=True)
    svc.update_campaign(db, campaign, body, user, client_ip(request))
    db.commit()
    return svc.campaign_out(db, campaign)


@router.post("/{campaign_id}/status", response_model=CampaignOut)
def change_status(
    campaign_id: uuid.UUID,
    body: CampaignAction,
    request: Request,
    user: OwnerOrAdmin,
    db: DbSession,
) -> CampaignOut:
    campaign = access.campaign_for(db, user, campaign_id, lock=True)
    svc.change_status(db, campaign, body.action, user, client_ip(request))
    db.commit()
    return svc.campaign_out(db, campaign)


@router.get("/{campaign_id}/matches", response_model=list[MatchResult])
def find_influencers(
    campaign_id: uuid.UUID,
    user: OwnerOrAdmin,
    db: DbSession,
    niche: Niche | None = None,
    min_followers: int | None = Query(None, ge=0),
    has_past_campaigns: bool | None = None,
) -> list[MatchResult]:
    campaign = access.campaign_for(db, user, campaign_id)
    return matching.find_matches(
        db,
        campaign,
        niche=niche.value if niche else None,
        min_followers=min_followers,
        has_past_campaigns=has_past_campaigns,
    )


@router.get("/{campaign_id}/deals", response_model=list[DealOut])
def campaign_deals(campaign_id: uuid.UUID, user: OwnerOrAdmin, db: DbSession) -> list[DealOut]:
    campaign = access.campaign_for(db, user, campaign_id)
    deals = db.scalars(
        select(Deal).where(Deal.campaign_id == campaign.id).order_by(Deal.created_at.desc())
    ).all()
    return deal_svc.deals_out(db, list(deals))


@router.post("/{campaign_id}/deals", response_model=DealOut, status_code=status.HTTP_201_CREATED)
def propose_deal(
    campaign_id: uuid.UUID,
    body: ProposeIn,
    request: Request,
    user: OwnerOrAdmin,
    db: DbSession,
) -> DealOut:
    campaign = access.campaign_for(db, user, campaign_id, lock=True)
    deal = deal_svc.propose(db, campaign, body, user, client_ip(request))
    db.commit()
    return deal_svc.deal_out(db, deal)
