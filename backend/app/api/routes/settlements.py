import uuid

from fastapi import APIRouter, Depends, Request, status

from app.api.deps import CurrentUser, DbSession, InfluencerUser, OwnerOrAdmin, client_ip
from app.schemas.common import Page, PageParams, page_params, paginate
from app.schemas.finance import InfluencerBalance, PayoutIn, PayoutOut, Period, Statement
from app.services import access
from app.services import settlements as svc

router = APIRouter(tags=["settlements"])


@router.get("/settlements/statement", response_model=Statement)
def statement(
    period: Period,
    user: OwnerOrAdmin,
    db: DbSession,
    business_id: uuid.UUID | None = None,
) -> Statement:
    return svc.statement(db, access.resolve_business(db, user, business_id), period)


@router.get("/settlements/balances", response_model=list[InfluencerBalance])
def balances(
    user: OwnerOrAdmin, db: DbSession, business_id: uuid.UUID | None = None
) -> list[InfluencerBalance]:
    return svc.balances_for_business(db, access.resolve_business(db, user, business_id))


@router.post("/payouts", response_model=PayoutOut, status_code=status.HTTP_201_CREATED)
def record_payout(body: PayoutIn, request: Request, user: OwnerOrAdmin, db: DbSession) -> PayoutOut:
    payout = svc.record_payout(db, user, body, client_ip(request))
    db.commit()
    return svc.payout_out(db, payout)


@router.get("/payouts", response_model=Page[PayoutOut])
def list_payouts(
    user: CurrentUser,
    db: DbSession,
    params: PageParams = Depends(page_params),
    business_id: uuid.UUID | None = None,
    influencer_id: uuid.UUID | None = None,
) -> Page[PayoutOut]:
    rows, total = paginate(db, svc.list_payouts(db, user, business_id, influencer_id), params)
    return Page(
        items=[svc.payout_out(db, p) for p in rows],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


@router.post("/payouts/{payout_id}/confirm", response_model=PayoutOut)
def confirm_payout(
    payout_id: uuid.UUID, request: Request, user: InfluencerUser, db: DbSession
) -> PayoutOut:
    payout = svc.confirm_payout(db, user, payout_id, client_ip(request))
    db.commit()
    return svc.payout_out(db, payout)
