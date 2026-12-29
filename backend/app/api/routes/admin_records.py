"""Admin only: every code and every bill, with the power to correct them."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import ColumnElement, or_, select

from app.api.deps import AdminUser, DbSession, client_ip
from app.models import Business, Campaign, Deal, InfluencerProfile, OfferCode, Redemption
from app.models.enums import CodeStatus, RedemptionStatus
from app.schemas.common import Page, PageParams, page_params, paginate
from app.schemas.records import BillCorrection, CodeOut, ReasonIn
from app.schemas.redemption import RedemptionOut, ReviewIn
from app.services import codes as code_svc
from app.services import redemptions as bill_svc

router = APIRouter(prefix="/admin", tags=["admin: codes and bills"])

Search = Annotated[str | None, Query(max_length=100)]


def _mentions(q: str, *also: Any) -> ColumnElement[bool]:
    """Matches the code, the creator, the campaign, the business or one of the columns in `also`.
    Needs OfferCode, Campaign, Business and InfluencerProfile in the query."""
    q = q.strip().lstrip("@")
    columns = (OfferCode.code, InfluencerProfile.handle, Campaign.title, Business.name, *also)
    found = [c.icontains(q, autoescape=True) for c in columns]
    return or_(*found, OfferCode.code == code_svc.normalize_code(q))


@router.get("/codes", response_model=Page[CodeOut])
def list_codes(
    _: AdminUser,
    db: DbSession,
    params: PageParams = Depends(page_params),
    q: Search = None,
    status: CodeStatus | None = None,
    business_id: uuid.UUID | None = None,
    influencer_id: uuid.UUID | None = None,
) -> Page[CodeOut]:
    stmt = (
        select(OfferCode)
        .join(Deal, Deal.id == OfferCode.deal_id)
        .join(Campaign, Campaign.id == Deal.campaign_id)
        .join(Business, Business.id == Campaign.business_id)
        .join(InfluencerProfile, InfluencerProfile.id == Deal.influencer_id)
        .order_by(OfferCode.issued_at.desc())
    )
    if q:
        stmt = stmt.where(_mentions(q))
    if status is not None:
        stmt = stmt.where(code_svc.has_status(status))
    if business_id is not None:
        stmt = stmt.where(Campaign.business_id == business_id)
    if influencer_id is not None:
        stmt = stmt.where(Deal.influencer_id == influencer_id)
    rows, total = paginate(db, stmt, params)
    return Page(
        items=code_svc.codes_out(db, rows),
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


@router.post("/codes/{code_id}/cancel", response_model=CodeOut)
def cancel_code(
    code_id: uuid.UUID, body: ReasonIn, request: Request, admin: AdminUser, db: DbSession
) -> CodeOut:
    code = code_svc.cancel(db, admin, code_id, body.reason, client_ip(request))
    db.commit()
    return code_svc.codes_out(db, [code])[0]


@router.get("/redemptions", response_model=Page[RedemptionOut])
def list_bills(
    _: AdminUser,
    db: DbSession,
    params: PageParams = Depends(page_params),
    q: Search = None,
    status: RedemptionStatus | None = None,
    campaign_id: uuid.UUID | None = None,
    business_id: uuid.UUID | None = None,
    influencer_id: uuid.UUID | None = None,
) -> Page[RedemptionOut]:
    stmt = (
        select(Redemption)
        .join(OfferCode, OfferCode.id == Redemption.code_id)
        .join(Deal, Deal.id == Redemption.deal_id)
        .join(Campaign, Campaign.id == Redemption.campaign_id)
        .join(Business, Business.id == Campaign.business_id)
        .join(InfluencerProfile, InfluencerProfile.id == Deal.influencer_id)
        .order_by(Redemption.created_at.desc())
    )
    if q:
        stmt = stmt.where(_mentions(q, Redemption.bill_number))
    if status is not None:
        stmt = stmt.where(Redemption.status == status)
    if campaign_id is not None:
        stmt = stmt.where(Redemption.campaign_id == campaign_id)
    if business_id is not None:
        stmt = stmt.where(Campaign.business_id == business_id)
    if influencer_id is not None:
        stmt = stmt.where(Deal.influencer_id == influencer_id)
    rows, total = paginate(db, stmt, params)
    return Page(
        items=[bill_svc.redemption_out(db, r) for r in rows],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


@router.post("/redemptions/{redemption_id}/review", response_model=RedemptionOut)
def review_bill(
    redemption_id: uuid.UUID, body: ReviewIn, request: Request, admin: AdminUser, db: DbSession
) -> RedemptionOut:
    bill = bill_svc.review(db, admin, redemption_id, body.decision, body.note, client_ip(request))
    db.commit()
    return bill_svc.redemption_out(db, bill)


@router.post("/redemptions/{redemption_id}/correct", response_model=RedemptionOut)
def correct_bill(
    redemption_id: uuid.UUID,
    body: BillCorrection,
    request: Request,
    admin: AdminUser,
    db: DbSession,
) -> RedemptionOut:
    bill = bill_svc.correct(db, admin, redemption_id, body, client_ip(request))
    db.commit()
    return bill_svc.redemption_out(db, bill)


@router.post("/redemptions/{redemption_id}/cancel", response_model=RedemptionOut)
def cancel_bill(
    redemption_id: uuid.UUID, body: ReasonIn, request: Request, admin: AdminUser, db: DbSession
) -> RedemptionOut:
    bill = bill_svc.cancel(db, admin, redemption_id, body.reason, client_ip(request))
    db.commit()
    return bill_svc.redemption_out(db, bill)
