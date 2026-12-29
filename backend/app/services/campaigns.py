"""Campaign create / update / status transitions and serialisation."""

import uuid

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import AppError, conflict, forbidden
from app.models import Branch, Business, Campaign, City, Deal, Locality, Redemption, User
from app.models.enums import BusinessStatus, CampaignStatus, DealStatus, Role
from app.schemas.campaign import (
    BranchBrief,
    CampaignIn,
    CampaignListItem,
    CampaignOut,
    CampaignUpdate,
    LocalityBrief,
)
from app.schemas.common import PageParams
from app.schemas.geo import CityOut
from app.services import access, audit, platform_settings
from app.services.deals import close_open_deals
from app.services.issuing import campaign_block_reason

TRANSITIONS: dict[str, tuple[set[CampaignStatus], CampaignStatus]] = {
    "launch": ({CampaignStatus.draft}, CampaignStatus.active),
    "pause": ({CampaignStatus.active}, CampaignStatus.paused),
    "resume": ({CampaignStatus.paused}, CampaignStatus.active),
    "complete": ({CampaignStatus.active, CampaignStatus.paused}, CampaignStatus.completed),
    "cancel": (
        {CampaignStatus.draft, CampaignStatus.active, CampaignStatus.paused},
        CampaignStatus.cancelled,
    ),
}
CLOSED = {CampaignStatus.completed, CampaignStatus.cancelled}


def _validate_targets(db: Session, city_id: uuid.UUID, locality_ids: list[uuid.UUID]) -> None:
    if db.get(City, city_id) is None:
        raise AppError(422, "validation_error", "Choose a target city from the list.")
    if locality_ids:
        found = db.scalars(select(Locality).where(Locality.id.in_(locality_ids))).all()
        if len(found) != len(set(locality_ids)) or any(loc.city_id != city_id for loc in found):
            raise AppError(422, "validation_error", "Target areas must be in the target city.")


def _validate_branches(db: Session, business_id: uuid.UUID, branch_ids: list[uuid.UUID]) -> None:
    found = set(
        db.scalars(
            select(Branch.id).where(Branch.id.in_(branch_ids), Branch.business_id == business_id)
        )
    )
    if found != set(branch_ids):
        raise AppError(422, "validation_error", "Pick branches that belong to this business.")


def _resolve_business(db: Session, actor: User, business_id: uuid.UUID | None) -> Business:
    if actor.role == Role.admin:
        if business_id is None:
            raise AppError(422, "validation_error", "Choose the business this campaign is for.")
        business = db.get(Business, business_id)
        if business is None:
            raise AppError(422, "validation_error", "Choose the business this campaign is for.")
        return business
    business = access.my_business(db, actor)
    if business_id is not None and business_id != business.id:
        raise forbidden("You can only create campaigns for your own business.")
    return business


def create_campaign(db: Session, actor: User, data: CampaignIn, ip: str | None) -> Campaign:
    business = _resolve_business(db, actor, data.business_id)
    if business.status == BusinessStatus.suspended:
        raise AppError(409, "business_suspended", "This business is suspended.")
    _validate_targets(db, data.target_city_id, data.target_locality_ids)
    _validate_branches(db, business.id, data.branch_ids)
    settings = platform_settings.get_all(db)
    campaign = Campaign(
        business_id=business.id,
        created_by_user_id=actor.id,
        is_managed=actor.role == Role.admin,
        title=data.title,
        offer_text=data.offer_text,
        terms=data.terms,
        target_city_id=data.target_city_id,
        target_locality_ids=list(dict.fromkeys(data.target_locality_ids)),
        target_age_brackets=[b.value for b in dict.fromkeys(data.target_age_brackets)],
        niches=[n.value for n in dict.fromkeys(data.niches)],
        default_commission_bps=data.default_commission_bps,
        budget_paise=data.budget_paise,
        min_bill_paise=data.min_bill_paise,
        max_redemptions=data.max_redemptions,
        code_expiry_hours=data.code_expiry_hours or settings["default_code_expiry_hours"],
        require_phone=data.require_phone,
        refund_window_days=(
            data.refund_window_days
            if data.refund_window_days is not None
            else settings["default_refund_window_days"]
        ),
        # Fee terms are copied now so later settings changes never alter this campaign.
        double_fee_per_bill_paise=settings["fee_per_bill_paise"],
        double_fee_cap_paise=settings["fee_cap_paise"],
        starts_at=data.starts_at,
        ends_at=data.ends_at,
        status=CampaignStatus.active if data.launch else CampaignStatus.draft,
        branch_ids=list(dict.fromkeys(data.branch_ids)),
    )
    db.add(campaign)
    db.flush()
    audit.record(
        db,
        actor_id=actor.id,
        action="campaign.created",
        entity_type="campaign",
        entity_id=campaign.id,
        data={"title": campaign.title, "managed": campaign.is_managed, "status": campaign.status},
        ip=ip,
    )
    return campaign


def update_campaign(
    db: Session, campaign: Campaign, data: CampaignUpdate, actor: User, ip: str | None
) -> Campaign:
    if campaign.status in CLOSED:
        raise AppError(409, "campaign_closed", "Finished campaigns can't be edited.")
    changes = data.model_dump(exclude_unset=True)
    nullable = {"terms", "min_bill_paise", "max_redemptions"}
    changes = {k: v for k, v in changes.items() if v is not None or k in nullable}
    city_id = changes.get("target_city_id", campaign.target_city_id)
    locality_ids = changes.get("target_locality_ids", campaign.target_locality_ids)
    if "target_city_id" in changes or "target_locality_ids" in changes:
        _validate_targets(db, city_id, locality_ids)
    if "branch_ids" in changes:
        _validate_branches(db, campaign.business_id, changes["branch_ids"])
    starts = changes.get("starts_at", campaign.starts_at)
    ends = changes.get("ends_at", campaign.ends_at)
    if ends <= starts:
        raise AppError(422, "validation_error", "The end date must be after the start date.")
    if changes.get("refund_window_days", 0) > campaign.refund_window_days and db.scalar(
        select(Redemption.id).where(Redemption.campaign_id == campaign.id).limit(1)
    ):
        raise conflict(
            "Bills were already recorded with the current refund window, so it can't be made "
            "longer.",
            code="refund_window_fixed",
        )
    for key in ("target_age_brackets", "niches"):
        if key in changes:
            changes[key] = [getattr(v, "value", v) for v in dict.fromkeys(changes[key])]
    for key in ("target_locality_ids", "branch_ids"):
        if key in changes:
            changes[key] = list(dict.fromkeys(changes[key]))
    for key, value in changes.items():
        setattr(campaign, key, value)
    if changes:
        audit.record(
            db,
            actor_id=actor.id,
            action="campaign.updated",
            entity_type="campaign",
            entity_id=campaign.id,
            data={"fields": sorted(changes)},
            ip=ip,
        )
    return campaign


def change_status(
    db: Session, campaign: Campaign, action: str, actor: User, ip: str | None
) -> Campaign:
    allowed_from, target = TRANSITIONS[action]
    if campaign.status not in allowed_from:
        raise AppError(
            409,
            "invalid_transition",
            f"A {campaign.status.value} campaign can't be {target.value}.",
        )
    if action in {"launch", "resume"} and campaign.business.status == BusinessStatus.suspended:
        raise AppError(409, "business_suspended", "This business is suspended.")
    old = campaign.status
    campaign.status = target
    if target in CLOSED:
        close_open_deals(db, campaign, actor)
    audit.record(
        db,
        actor_id=actor.id,
        action="campaign.status_changed",
        entity_type="campaign",
        entity_id=campaign.id,
        data={"old": old.value, "new": target.value},
        ip=ip,
    )
    return campaign


def _deal_counts(db: Session, campaign_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict[str, int]]:
    rows = db.execute(
        select(Deal.campaign_id, Deal.status, func.count())
        .where(Deal.campaign_id.in_(campaign_ids))
        .group_by(Deal.campaign_id, Deal.status)
    ).all()
    out: dict[uuid.UUID, dict[str, int]] = {cid: {} for cid in campaign_ids}
    for cid, status, n in rows:
        out[cid][status.value] = n
    return out


def campaign_out(db: Session, campaign: Campaign) -> CampaignOut:
    branches = db.scalars(select(Branch).where(Branch.id.in_(campaign.branch_ids))).all()
    by_id = {b.id: b for b in branches}
    localities = db.scalars(
        select(Locality).where(Locality.id.in_(campaign.target_locality_ids))
    ).all()
    loc_by_id = {loc.id: loc for loc in localities}
    city = db.get(City, campaign.target_city_id)
    assert city is not None
    reason = campaign_block_reason(db, campaign, clock.now())
    return CampaignOut(
        id=campaign.id,
        business_id=campaign.business_id,
        business_name=campaign.business.name,
        is_managed=campaign.is_managed,
        title=campaign.title,
        offer_text=campaign.offer_text,
        terms=campaign.terms,
        target_city=CityOut.model_validate(city),
        target_localities=[
            LocalityBrief(id=i, name=loc_by_id[i].name)
            for i in campaign.target_locality_ids
            if i in loc_by_id
        ],
        target_age_brackets=list(campaign.target_age_brackets),
        niches=list(campaign.niches),
        default_commission_bps=campaign.default_commission_bps,
        budget_paise=campaign.budget_paise,
        min_bill_paise=campaign.min_bill_paise,
        max_redemptions=campaign.max_redemptions,
        code_expiry_hours=campaign.code_expiry_hours,
        require_phone=campaign.require_phone,
        refund_window_days=campaign.refund_window_days,
        double_fee_per_bill_paise=campaign.double_fee_per_bill_paise,
        double_fee_cap_paise=campaign.double_fee_cap_paise,
        starts_at=campaign.starts_at,
        ends_at=campaign.ends_at,
        status=campaign.status,
        branches=[
            BranchBrief(
                id=b.id,
                name=b.name,
                address=b.address,
                locality_name=b.locality.name,
                is_active=b.is_active,
            )
            for i in campaign.branch_ids
            if (b := by_id.get(i)) is not None
        ],
        deal_counts=_deal_counts(db, [campaign.id])[campaign.id],
        can_issue_codes=reason is None,
        issue_block_reason=reason,
        created_at=campaign.created_at,
        updated_at=campaign.updated_at,
    )


def list_campaigns(
    db: Session,
    actor: User,
    params: PageParams,
    status: CampaignStatus | None,
    business_id: uuid.UUID | None,
    q: str | None,
    managed: bool | None,
) -> tuple[list[CampaignListItem], int]:
    accepted = func.count(case((Deal.status.in_([DealStatus.accepted, DealStatus.ended]), 1)))
    open_ = func.count(case((Deal.status.in_([DealStatus.proposed, DealStatus.countered]), 1)))
    stmt = (
        select(Campaign, Business.name, accepted, open_)
        .join(Business, Business.id == Campaign.business_id)
        .outerjoin(Deal, Deal.campaign_id == Campaign.id)
        .group_by(Campaign.id, Business.name)
    )
    if actor.role != Role.admin:
        stmt = stmt.where(Business.owner_user_id == actor.id)
    if business_id is not None:
        stmt = stmt.where(Campaign.business_id == business_id)
    if status is not None:
        stmt = stmt.where(Campaign.status == status)
    if managed is not None:
        stmt = stmt.where(Campaign.is_managed.is_(managed))
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Campaign.title.ilike(like), Business.name.ilike(like)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(
        stmt.order_by(Campaign.created_at.desc()).limit(params.page_size).offset(params.offset)
    ).all()
    items = [
        CampaignListItem(
            id=c.id,
            business_id=c.business_id,
            business_name=name,
            is_managed=c.is_managed,
            title=c.title,
            offer_text=c.offer_text,
            status=c.status,
            starts_at=c.starts_at,
            ends_at=c.ends_at,
            default_commission_bps=c.default_commission_bps,
            budget_paise=c.budget_paise,
            accepted_deals=acc,
            open_proposals=op,
            created_at=c.created_at,
        )
        for c, name, acc, op in rows
    ]
    return items, total
