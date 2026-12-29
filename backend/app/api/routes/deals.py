import uuid
from collections.abc import Callable

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, DbSession, client_ip
from app.core.errors import forbidden
from app.models import Business, Campaign, Deal, InfluencerProfile, User
from app.models.enums import DealStatus, Role
from app.schemas.common import Page, PageParams, page_params, paginate
from app.schemas.deal import CounterIn, DealActionIn, DealDetail, DealOut
from app.services import access
from app.services import deals as svc

router = APIRouter(prefix="/deals", tags=["deals"])


@router.get("", response_model=Page[DealOut])
def list_deals(
    user: CurrentUser,
    db: DbSession,
    params: PageParams = Depends(page_params),
    status: DealStatus | None = None,
    campaign_id: uuid.UUID | None = None,
    business_id: uuid.UUID | None = None,
    influencer_id: uuid.UUID | None = None,
    q: str | None = Query(None, max_length=100),
) -> Page[DealOut]:
    stmt = (
        select(Deal)
        .join(InfluencerProfile, InfluencerProfile.id == Deal.influencer_id)
        .join(Campaign, Campaign.id == Deal.campaign_id)
        .join(Business, Business.id == Campaign.business_id)
        .order_by(Deal.updated_at.desc())
    )
    if user.role == Role.influencer:
        stmt = stmt.where(InfluencerProfile.user_id == user.id)
    elif user.role == Role.business_owner:
        stmt = stmt.where(Business.owner_user_id == user.id)
    elif user.role != Role.admin:
        raise forbidden("Your account type can't view deals.")
    if q and (words := q.strip().lstrip("@")):
        columns = (InfluencerProfile.handle, Campaign.title, Business.name)
        stmt = stmt.where(or_(*(c.icontains(words, autoescape=True) for c in columns)))
    if business_id is not None:
        stmt = stmt.where(Campaign.business_id == business_id)
    if influencer_id is not None:
        stmt = stmt.where(Deal.influencer_id == influencer_id)
    if status is not None:
        stmt = stmt.where(Deal.status == status)
    if campaign_id is not None:
        stmt = stmt.where(Deal.campaign_id == campaign_id)
    rows, total = paginate(db, stmt, params)
    return Page(
        items=svc.deals_out(db, rows), total=total, page=params.page, page_size=params.page_size
    )


@router.get("/{deal_id}", response_model=DealDetail)
def get_deal(deal_id: uuid.UUID, user: CurrentUser, db: DbSession) -> DealDetail:
    return svc.deal_detail(db, access.deal_for(db, user, deal_id))


def _act(
    db: Session,
    user: User,
    deal_id: uuid.UUID,
    fn: Callable[[Deal], Deal],
) -> DealDetail:
    deal = fn(access.deal_for(db, user, deal_id, lock=True))
    db.commit()
    return svc.deal_detail(db, deal)


@router.post("/{deal_id}/counter", response_model=DealDetail)
def counter(
    deal_id: uuid.UUID, body: CounterIn, request: Request, user: CurrentUser, db: DbSession
) -> DealDetail:
    return _act(db, user, deal_id, lambda d: svc.counter(db, d, body, user, client_ip(request)))


@router.post("/{deal_id}/accept", response_model=DealDetail)
def accept(
    deal_id: uuid.UUID, body: DealActionIn, request: Request, user: CurrentUser, db: DbSession
) -> DealDetail:
    return _act(
        db, user, deal_id, lambda d: svc.accept(db, d, user, client_ip(request), body.message)
    )


@router.post("/{deal_id}/decline", response_model=DealDetail)
def decline(
    deal_id: uuid.UUID, body: DealActionIn, request: Request, user: CurrentUser, db: DbSession
) -> DealDetail:
    return _act(
        db, user, deal_id, lambda d: svc.decline(db, d, user, client_ip(request), body.message)
    )


@router.post("/{deal_id}/withdraw", response_model=DealDetail)
def withdraw(
    deal_id: uuid.UUID, body: DealActionIn, request: Request, user: CurrentUser, db: DbSession
) -> DealDetail:
    return _act(
        db, user, deal_id, lambda d: svc.withdraw(db, d, user, client_ip(request), body.message)
    )


@router.post("/{deal_id}/end", response_model=DealDetail)
def end(
    deal_id: uuid.UUID, body: DealActionIn, request: Request, user: CurrentUser, db: DbSession
) -> DealDetail:
    return _act(db, user, deal_id, lambda d: svc.end(db, d, user, client_ip(request), body.message))
