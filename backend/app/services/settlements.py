"""Monthly statements and influencer payouts (BRIEF §7.9).

The business pays influencers directly; NextBanyan only records what is owed (verified commission)
and what was paid, so both sides see the same outstanding balance.
"""

import uuid
from collections import defaultdict

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import AppError, forbidden, not_found
from app.models import (
    Business,
    Campaign,
    Deal,
    InfluencerPayout,
    InfluencerProfile,
    Redemption,
    User,
)
from app.models.enums import DealStatus, RedemptionStatus, Role
from app.schemas.finance import InfluencerBalance, PayoutIn, PayoutOut, Statement, StatementRow
from app.services import access, audit, notifications
from app.services.reports import earned_commission, payout_sums


def _rupees(paise: int) -> str:
    whole, frac = divmod(paise, 100)
    return f"₹{whole:,}" + (f".{frac:02d}" if frac else "")


def payout_out(db: Session, p: InfluencerPayout) -> PayoutOut:
    business = db.get(Business, p.business_id)
    influencer = db.get(InfluencerProfile, p.influencer_id)
    recorder = db.get(User, p.recorded_by_user_id)
    assert business is not None and influencer is not None
    return PayoutOut(
        id=p.id,
        business_id=p.business_id,
        business_name=business.name,
        influencer_id=p.influencer_id,
        influencer_handle=influencer.handle,
        influencer_name=influencer.display_name,
        period=p.period,
        amount_paise=p.amount_paise,
        reference=p.reference,
        paid_at=p.paid_at,
        recorded_by_name=recorder.full_name if recorder else None,
        influencer_confirmed_at=p.influencer_confirmed_at,
        note=p.note,
        created_at=p.created_at,
    )


def balances_for_business(db: Session, business: Business) -> list[InfluencerBalance]:
    earned = earned_commission(db, business_id=business.id)
    paid = payout_sums(db, business_id=business.id)
    ids = {i for _, i in earned} | {i for _, i in paid}
    profiles = {
        p.id: p for p in db.scalars(select(InfluencerProfile).where(InfluencerProfile.id.in_(ids)))
    }
    rows = []
    for iid in ids:
        e = earned.get((business.id, iid), 0)
        p, c = paid.get((business.id, iid), (0, 0))
        rows.append(
            InfluencerBalance(
                influencer_id=iid,
                handle=profiles[iid].handle,
                display_name=profiles[iid].display_name,
                earned_paise=e,
                paid_paise=p,
                confirmed_paise=c,
                outstanding_paise=e - p,
            )
        )
    rows.sort(key=lambda r: (-r.outstanding_paise, r.handle))
    return rows


def statement(db: Session, business: Business, period: str) -> Statement:
    """Bills verified during `period` (India time), grouped by influencer."""
    start, end = clock.period_bounds(period)
    rows = db.execute(
        select(
            Deal.influencer_id,
            func.count(),
            func.coalesce(func.sum(Redemption.bill_amount_paise), 0),
            func.coalesce(func.sum(Redemption.commission_paise), 0),
        )
        .join(Deal, Deal.id == Redemption.deal_id)
        .join(Campaign, Campaign.id == Redemption.campaign_id)
        .where(
            Campaign.business_id == business.id,
            Redemption.status == RedemptionStatus.verified,
            Redemption.verified_at >= start,
            Redemption.verified_at < end,
        )
        .group_by(Deal.influencer_id)
    ).all()
    payouts = list(
        db.scalars(
            select(InfluencerPayout)
            .where(InfluencerPayout.business_id == business.id, InfluencerPayout.period == period)
            .order_by(InfluencerPayout.paid_at)
        )
    )
    paid_by: dict[uuid.UUID, int] = defaultdict(int)
    for p in payouts:
        paid_by[p.influencer_id] += p.amount_paise
    ids = {r[0] for r in rows} | set(paid_by)
    profiles = {
        p.id: p for p in db.scalars(select(InfluencerProfile).where(InfluencerProfile.id.in_(ids)))
    }
    found = {iid: (n, int(sales), int(comm)) for iid, n, sales, comm in rows}
    statement_rows = sorted(
        (
            StatementRow(
                influencer_id=iid,
                handle=profiles[iid].handle,
                display_name=profiles[iid].display_name,
                verified_bills=found.get(iid, (0, 0, 0))[0],
                sales_paise=found.get(iid, (0, 0, 0))[1],
                commission_paise=found.get(iid, (0, 0, 0))[2],
                paid_for_period_paise=paid_by.get(iid, 0),
            )
            for iid in ids
        ),
        key=lambda r: (-r.commission_paise, r.handle),
    )
    return Statement(
        business_id=business.id,
        business_name=business.name,
        period=period,
        rows=statement_rows,
        verified_bills=sum(r.verified_bills for r in statement_rows),
        sales_paise=sum(r.sales_paise for r in statement_rows),
        commission_paise=sum(r.commission_paise for r in statement_rows),
        paid_for_period_paise=sum(r.paid_for_period_paise for r in statement_rows),
        payouts=[payout_out(db, p) for p in payouts],
        balances=balances_for_business(db, business),
    )


def record_payout(db: Session, actor: User, data: PayoutIn, ip: str | None) -> InfluencerPayout:
    business = access.resolve_business(db, actor, data.business_id)
    influencer = db.get(InfluencerProfile, data.influencer_id)
    worked_together = (
        influencer is not None
        and db.scalar(
            select(Deal.id)
            .join(Campaign, Campaign.id == Deal.campaign_id)
            .where(
                Campaign.business_id == business.id,
                Deal.influencer_id == influencer.id,
                Deal.status.in_([DealStatus.accepted, DealStatus.ended]),
            )
            .limit(1)
        )
        is not None
    )
    if influencer is None or not worked_together:
        raise AppError(
            422,
            "validation_error",
            "You can only record payments to influencers you've worked with.",
        )
    payout = InfluencerPayout(
        business_id=business.id,
        influencer_id=influencer.id,
        period=data.period,
        amount_paise=data.amount_paise,
        reference=data.reference,
        paid_at=data.paid_at or clock.now(),
        recorded_by_user_id=actor.id,
        note=data.note,
    )
    db.add(payout)
    db.flush()
    audit.record(
        db,
        actor_id=actor.id,
        action="payout.recorded",
        entity_type="payout",
        entity_id=payout.id,
        data={
            "business_id": str(business.id),
            "influencer_id": str(influencer.id),
            "business": business.name,
            "page": f"@{influencer.handle}",
            "amount_paise": data.amount_paise,
            "period": data.period,
            "reference": data.reference,
        },
        ip=ip,
    )
    notifications.notify(
        db,
        influencer.user_id,
        "payment_recorded",
        f"{business.name} recorded a payment of {_rupees(data.amount_paise)}",
        f"Reference {data.reference}. Confirm once it reaches you.",
        "/app/earnings",
    )
    return payout


def confirm_payout(
    db: Session, user: User, payout_id: uuid.UUID, ip: str | None
) -> InfluencerPayout:
    payout = db.get(InfluencerPayout, payout_id)
    if payout is None:
        raise not_found("Payment")
    profile = access.my_influencer_profile(db, user)
    if payout.influencer_id != profile.id:
        raise forbidden("This payment isn't to you.")
    if payout.influencer_confirmed_at is not None:
        raise AppError(409, "already_confirmed", "You already confirmed this payment.")
    payout.influencer_confirmed_at = clock.now()
    business = db.get(Business, payout.business_id)
    assert business is not None
    audit.record(
        db,
        actor_id=user.id,
        action="payout.confirmed",
        entity_type="payout",
        entity_id=payout.id,
        data={
            "business_id": str(business.id),
            "influencer_id": str(profile.id),
            "business": business.name,
            "page": f"@{profile.handle}",
            "amount_paise": payout.amount_paise,
        },
        ip=ip,
    )
    notifications.notify(
        db,
        business.owner_user_id,
        "payment_confirmed",
        f"@{profile.handle} confirmed your payment of {_rupees(payout.amount_paise)}",
        f"Reference {payout.reference}.",
        "/app/payments",
    )
    return payout


def list_payouts(
    db: Session,
    user: User,
    business_id: uuid.UUID | None,
    influencer_id: uuid.UUID | None,
) -> Select[tuple[InfluencerPayout]]:
    stmt = select(InfluencerPayout).order_by(InfluencerPayout.paid_at.desc())
    if user.role == Role.influencer:
        stmt = stmt.where(
            InfluencerPayout.influencer_id == access.my_influencer_profile(db, user).id
        )
    elif user.role == Role.business_owner:
        stmt = stmt.where(InfluencerPayout.business_id == access.my_business(db, user).id)
    elif user.role != Role.admin:
        raise forbidden("Your account type can't view payments.")
    if business_id is not None:
        stmt = stmt.where(InfluencerPayout.business_id == business_id)
    if influencer_id is not None:
        stmt = stmt.where(InfluencerPayout.influencer_id == influencer_id)
    return stmt
