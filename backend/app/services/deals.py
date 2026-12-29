"""Deal negotiation: propose → (counter) → accept / decline / withdraw → end.

Every step writes a `deal_events` row (the negotiation history), notifies the other side and
writes an audit-log entry.
"""

import uuid
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import acting, clock
from app.core.config import get_settings
from app.core.errors import AppError, forbidden
from app.core.validators import slugify
from app.models import Branch, Campaign, Deal, DealEvent, InfluencerProfile, User
from app.models.enums import (
    BusinessStatus,
    CampaignStatus,
    DealEventType,
    DealStatus,
    Role,
    VerificationStatus,
)
from app.schemas.deal import (
    CounterIn,
    DealCampaignBrief,
    DealDetail,
    DealEventOut,
    DealInfluencerBrief,
    DealOut,
    ProposeIn,
)
from app.services import audit, notifications

Side = Literal["business", "influencer"]
OPEN_OR_ACTIVE = (DealStatus.proposed, DealStatus.countered, DealStatus.accepted)
BY_TEAM = "by_team"  # in an event: an admin did it, in the person's account


def _pct(bps: int) -> str:
    v = bps / 100
    return f"{v:g}%"


def _rupees(paise: int) -> str:
    whole, frac = divmod(paise, 100)
    s = f"{whole:,}"
    return f"₹{s}" + (f".{frac:02d}" if frac else "")


def side_of(user: User, deal: Deal) -> Side:
    if user.role == Role.influencer and deal.influencer.user_id == user.id:
        return "influencer"
    if user.role == Role.admin or (
        user.role == Role.business_owner and deal.campaign.business.owner_user_id == user.id
    ):
        return "business"
    raise forbidden("This deal isn't yours.")


def awaiting(deal: Deal) -> Side | None:
    if deal.status == DealStatus.proposed:
        return "influencer"
    if deal.status == DealStatus.countered:
        return "business"
    return None


def offer_url(deal: Deal) -> str | None:
    if not deal.slug:
        return None
    return f"{get_settings().public_base_url.rstrip('/')}/o/{deal.slug}"


def _business_recipients(campaign: Campaign) -> set[uuid.UUID]:
    return {campaign.business.owner_user_id, campaign.created_by_user_id}


def _event(
    db: Session, deal: Deal, actor: User | None, type_: DealEventType, payload: dict[str, Any]
) -> None:
    if actor is not None and acting.current(db) is not None:
        payload = {**payload, BY_TEAM: True}
    db.add(
        DealEvent(
            deal_id=deal.id,
            actor_user_id=actor.id if actor else None,
            type=type_,
            payload=payload,
        )
    )


def _audit(
    db: Session, deal: Deal, actor: User | None, action: str, ip: str | None, **data: Any
) -> None:
    audit.record(
        db,
        actor_id=actor.id if actor else None,
        action=f"deal.{action}",
        entity_type="deal",
        entity_id=deal.id,
        data={"status": deal.status.value, **data},
        ip=ip,
    )


def _require(deal: Deal, statuses: set[DealStatus], what: str) -> None:
    if deal.status not in statuses:
        raise AppError(
            409, "invalid_transition", f"You can't {what} a deal that is {deal.status.value}."
        )


def _require_open_campaign(campaign: Campaign) -> None:
    if campaign.status in (CampaignStatus.completed, CampaignStatus.cancelled):
        raise AppError(409, "campaign_closed", "This campaign has finished.")
    if campaign.business.status == BusinessStatus.suspended:
        raise AppError(409, "business_suspended", "This business is suspended.")


def _unique_slug(db: Session, deal: Deal) -> str:
    base = f"{slugify(deal.campaign.business.name, 36)}-x-{slugify(deal.influencer.handle, 36)}"
    slug, n = base, 2
    while db.scalar(select(Deal.id).where(Deal.slug == slug)) is not None:
        slug, n = f"{base}-{n}", n + 1
    return slug


# ---- actions ----------------------------------------------------------------------------------


def propose(db: Session, campaign: Campaign, data: ProposeIn, actor: User, ip: str | None) -> Deal:
    _require_open_campaign(campaign)
    influencer = db.get(InfluencerProfile, data.influencer_id)
    if influencer is None or influencer.verification_status != VerificationStatus.verified:
        raise AppError(422, "influencer_not_verified", "You can only invite verified influencers.")
    if influencer.is_designer:
        raise AppError(
            422, "is_designer", "Meme designers work in Launch Campaigns, not local promotions."
        )
    if data.budget_paise is not None and data.budget_paise > campaign.budget_paise:
        raise AppError(
            422, "validation_error", "An influencer's budget can't exceed the campaign budget."
        )
    open_deal = db.scalar(
        select(Deal.id).where(
            Deal.campaign_id == campaign.id,
            Deal.influencer_id == influencer.id,
            Deal.status.in_(OPEN_OR_ACTIVE),
        )
    )
    if open_deal is not None:
        raise AppError(
            409,
            "already_invited",
            f"@{influencer.handle} already has an open deal for this campaign.",
            {"deal_id": str(open_deal)},
        )
    deal = Deal(
        campaign_id=campaign.id,
        influencer_id=influencer.id,
        status=DealStatus.proposed,
        commission_bps=data.commission_bps or campaign.default_commission_bps,
        budget_paise=data.budget_paise,
        message=data.message,
    )
    db.add(deal)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            409,
            "already_invited",
            f"@{influencer.handle} already has an open deal for this campaign.",
        ) from exc
    db.refresh(deal)
    terms = {"commission_bps": deal.commission_bps, "budget_paise": deal.budget_paise}
    _event(db, deal, actor, DealEventType.proposed, {**terms, "message": data.message})
    notifications.notify(
        db,
        influencer.user_id,
        "deal_proposed",
        f"New proposal from {campaign.business.name}",
        f"{campaign.title}: {campaign.offer_text} · {_pct(deal.commission_bps)} commission",
        f"/app/deals/{deal.id}",
    )
    _audit(db, deal, actor, "proposed", ip, **terms)
    return deal


def counter(db: Session, deal: Deal, data: CounterIn, actor: User, ip: str | None) -> Deal:
    if side_of(actor, deal) != "influencer":
        raise forbidden("Only the influencer can send a counter-offer.")
    _require(deal, {DealStatus.proposed}, "counter")
    _require_open_campaign(deal.campaign)
    new_commission = data.commission_bps or deal.commission_bps
    new_budget = data.budget_paise if data.budget_paise is not None else deal.budget_paise
    if new_commission == deal.commission_bps and new_budget == deal.budget_paise:
        raise AppError(422, "validation_error", "Your counter-offer has the same terms.")
    if new_budget is not None and new_budget > deal.campaign.budget_paise:
        raise AppError(422, "validation_error", "The budget can't exceed the campaign budget.")
    previous = {"commission_bps": deal.commission_bps, "budget_paise": deal.budget_paise}
    deal.commission_bps = new_commission
    deal.budget_paise = new_budget
    deal.status = DealStatus.countered
    terms = {"commission_bps": new_commission, "budget_paise": new_budget}
    _event(
        db,
        deal,
        actor,
        DealEventType.countered,
        {**terms, "previous": previous, "message": data.message},
    )
    body = f"New terms: {_pct(new_commission)} commission"
    if new_budget is not None:
        body += f", budget {_rupees(new_budget)}"
    if data.message:
        body += f". “{data.message}”"
    for uid in _business_recipients(deal.campaign):
        notifications.notify(
            db,
            uid,
            "deal_countered",
            f"@{deal.influencer.handle} sent a counter-offer",
            body,
            f"/app/deals/{deal.id}",
        )
    _audit(db, deal, actor, "countered", ip, previous=previous, **terms)
    return deal


def accept(
    db: Session, deal: Deal, actor: User, ip: str | None, message: str | None = None
) -> Deal:
    side = side_of(actor, deal)
    if side == "influencer":
        _require(deal, {DealStatus.proposed}, "accept")
    else:
        _require(deal, {DealStatus.countered}, "accept")
    _require_open_campaign(deal.campaign)
    deal.status = DealStatus.accepted
    deal.accepted_at = clock.now()
    deal.slug = _unique_slug(db, deal)
    terms = {"commission_bps": deal.commission_bps, "budget_paise": deal.budget_paise}
    _event(db, deal, actor, DealEventType.accepted, {**terms, "message": message})
    title = f"Deal accepted: {deal.campaign.title}"
    if side == "influencer":
        for uid in _business_recipients(deal.campaign):
            notifications.notify(
                db,
                uid,
                "deal_accepted",
                title,
                f"@{deal.influencer.handle} accepted at {_pct(deal.commission_bps)}. "
                "Their offer link is live.",
                f"/app/deals/{deal.id}",
            )
    else:
        notifications.notify(
            db,
            deal.influencer.user_id,
            "deal_accepted",
            title,
            f"{deal.campaign.business.name} accepted your counter-offer. "
            "Copy your offer link for your bio.",
            f"/app/deals/{deal.id}",
        )
    _audit(db, deal, actor, "accepted", ip, slug=deal.slug, **terms)
    return deal


def decline(
    db: Session, deal: Deal, actor: User, ip: str | None, message: str | None = None
) -> Deal:
    if side_of(actor, deal) != "influencer":
        raise forbidden("Only the influencer can decline a proposal.")
    _require(deal, {DealStatus.proposed}, "decline")
    deal.status = DealStatus.declined
    _event(db, deal, actor, DealEventType.declined, {"message": message})
    for uid in _business_recipients(deal.campaign):
        notifications.notify(
            db,
            uid,
            "deal_declined",
            f"@{deal.influencer.handle} declined",
            f"{deal.campaign.title}" + (f": “{message}”" if message else ""),
            f"/app/deals/{deal.id}",
        )
    _audit(db, deal, actor, "declined", ip)
    return deal


def withdraw(
    db: Session, deal: Deal, actor: User, ip: str | None, message: str | None = None
) -> Deal:
    if side_of(actor, deal) != "business":
        raise forbidden("Only the business can withdraw a proposal.")
    _require(deal, {DealStatus.proposed, DealStatus.countered}, "withdraw")
    deal.status = DealStatus.withdrawn
    _event(db, deal, actor, DealEventType.withdrawn, {"message": message})
    notifications.notify(
        db,
        deal.influencer.user_id,
        "deal_withdrawn",
        f"{deal.campaign.business.name} withdrew their proposal",
        deal.campaign.title,
        f"/app/deals/{deal.id}",
    )
    _audit(db, deal, actor, "withdrawn", ip)
    return deal


def end(db: Session, deal: Deal, actor: User, ip: str | None, message: str | None = None) -> Deal:
    if side_of(actor, deal) != "business":
        raise forbidden("Only the business can end a deal.")
    _require(deal, {DealStatus.accepted}, "end")
    deal.status = DealStatus.ended
    deal.ended_at = clock.now()
    _event(db, deal, actor, DealEventType.ended, {"message": message})
    notifications.notify(
        db,
        deal.influencer.user_id,
        "deal_ended",
        f"{deal.campaign.business.name} ended your offer",
        f"{deal.campaign.title}: no new codes will be issued.",
        f"/app/deals/{deal.id}",
    )
    _audit(db, deal, actor, "ended", ip)
    return deal


def close_open_deals(db: Session, campaign: Campaign, actor: User | None) -> None:
    """Called when a campaign completes or is cancelled."""
    deals = db.scalars(
        select(Deal).where(
            Deal.campaign_id == campaign.id,
            Deal.status.in_([DealStatus.proposed, DealStatus.countered, DealStatus.accepted]),
        )
    ).all()
    for deal in deals:
        if deal.status == DealStatus.accepted:
            deal.status = DealStatus.ended
            deal.ended_at = clock.now()
            _event(db, deal, actor, DealEventType.ended, {"reason": "campaign_closed"})
        else:
            deal.status = DealStatus.withdrawn
            _event(db, deal, actor, DealEventType.withdrawn, {"reason": "campaign_closed"})
        _audit(db, deal, actor, "closed_with_campaign", None)


# ---- serialisation ----------------------------------------------------------------------------


def _branch_areas(db: Session, campaigns: list[Campaign]) -> dict[uuid.UUID, list[str]]:
    ids = {bid for c in campaigns for bid in c.branch_ids}
    branches = {b.id: b for b in db.scalars(select(Branch).where(Branch.id.in_(ids)))}
    return {
        c.id: sorted({branches[b].locality.name for b in c.branch_ids if b in branches})
        for c in campaigns
    }


def deal_out(db: Session, deal: Deal, areas: dict[uuid.UUID, list[str]] | None = None) -> DealOut:
    c = deal.campaign
    areas = areas if areas is not None else _branch_areas(db, [c])
    i = deal.influencer
    return DealOut(
        id=deal.id,
        status=deal.status,
        commission_bps=deal.commission_bps,
        budget_paise=deal.budget_paise,
        message=deal.message,
        slug=deal.slug,
        offer_url=offer_url(deal),
        accepted_at=deal.accepted_at,
        ended_at=deal.ended_at,
        awaiting=awaiting(deal),
        campaign=DealCampaignBrief(
            id=c.id,
            title=c.title,
            offer_text=c.offer_text,
            terms=c.terms,
            business_id=c.business_id,
            business_name=c.business.name,
            status=c.status,
            is_managed=c.is_managed,
            starts_at=c.starts_at,
            ends_at=c.ends_at,
            default_commission_bps=c.default_commission_bps,
            budget_paise=c.budget_paise,
            branch_areas=areas.get(c.id, []),
        ),
        influencer=DealInfluencerBrief(
            id=i.id,
            handle=i.handle,
            display_name=i.display_name,
            follower_count=i.follower_count,
            avatar_url=i.avatar_url,
            niches=list(i.niches),
        ),
        created_at=deal.created_at,
        updated_at=deal.updated_at,
    )


def deals_out(db: Session, deals: list[Deal]) -> list[DealOut]:
    areas = _branch_areas(db, list({d.campaign_id: d.campaign for d in deals}.values()))
    return [deal_out(db, d, areas) for d in deals]


def deal_detail(db: Session, deal: Deal) -> DealDetail:
    events = db.execute(
        select(DealEvent, User)
        .outerjoin(User, User.id == DealEvent.actor_user_id)
        .where(DealEvent.deal_id == deal.id)
        .order_by(DealEvent.created_at, DealEvent.id)
    ).all()

    def actor_side(user: User | None) -> Literal["business", "influencer", "admin", "system"]:
        if user is None:
            return "system"
        if user.role == Role.admin:
            return "admin"
        return "influencer" if user.role == Role.influencer else "business"

    def actor_name(user: User | None, event: DealEvent) -> str | None:
        if user is None:
            return None
        by_team = (event.payload or {}).get(BY_TEAM)
        return f"NextBanyan for {user.full_name}" if by_team else user.full_name

    return DealDetail(
        **deal_out(db, deal).model_dump(),
        events=[
            DealEventOut(
                id=e.id,
                type=e.type,
                actor_name=actor_name(u, e),
                actor_side=actor_side(u),
                payload=e.payload or {},
                created_at=e.created_at,
            )
            for e, u in events
        ],
    )
