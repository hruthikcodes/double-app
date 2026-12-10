"""Café staff: redeem codes against paid bills, refunds, today's list (BRIEF §7.6)."""

import uuid

from fastapi import APIRouter, Request, status

from app.api.deps import DbSession, Redeemer, client_ip
from app.core.rate_limit import limiter
from app.schemas.redemption import (
    LookupIn,
    LookupOut,
    RedeemBranch,
    RedeemIn,
    RedemptionOut,
    RefundIn,
)
from app.services import redemptions as svc
from app.services.codes import effective_status

router = APIRouter(tags=["redemption"])


@router.get("/redeem/branches", response_model=list[RedeemBranch])
def my_branches(user: Redeemer, db: DbSession) -> list[RedeemBranch]:
    return svc.branches_for(db, user)


@router.post("/redeem/lookup", response_model=LookupOut)
@limiter.limit("30/minute")
def lookup(body: LookupIn, request: Request, user: Redeemer, db: DbSession) -> LookupOut:
    code = svc.lookup(db, user, body.branch_id, body.code)
    deal = code.deal
    campaign = deal.campaign
    return LookupOut(
        code=code.code,
        code_status=effective_status(code),
        issued_at=code.issued_at,
        expires_at=code.expires_at,
        business_name=campaign.business.name,
        campaign_title=campaign.title,
        offer_text=campaign.offer_text,
        terms=campaign.terms,
        influencer_handle=deal.influencer.handle,
        influencer_name=deal.influencer.display_name,
        min_bill_paise=campaign.min_bill_paise,
        commission_bps=deal.commission_bps,
    )


@router.post("/redeem", response_model=RedemptionOut, status_code=status.HTTP_201_CREATED)
@limiter.limit("30/minute")
def redeem(body: RedeemIn, request: Request, user: Redeemer, db: DbSession) -> RedemptionOut:
    redemption = svc.redeem(db, user, body, client_ip(request))
    db.commit()
    return svc.redemption_out(db, redemption)


@router.get("/redeem/today", response_model=list[RedemptionOut])
def today(branch_id: uuid.UUID, user: Redeemer, db: DbSession) -> list[RedemptionOut]:
    return [svc.redemption_out(db, r) for r in svc.today_at_branch(db, user, branch_id)]


@router.post("/redemptions/{redemption_id}/refund", response_model=RedemptionOut)
def refund(
    redemption_id: uuid.UUID, body: RefundIn, request: Request, user: Redeemer, db: DbSession
) -> RedemptionOut:
    redemption = svc.refund(db, user, redemption_id, body.note, client_ip(request))
    db.commit()
    return svc.redemption_out(db, redemption)
