"""Linking codes to paid bills, refunds, admin review and fee recomputation (BRIEF §7.6–7.7)."""

import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import AppError, conflict, forbidden, not_found
from app.models import Branch, Business, Campaign, OfferCode, Redemption, User
from app.models.enums import BusinessStatus, CampaignStatus, CodeStatus, RedemptionStatus
from app.schemas.records import BillCorrection
from app.schemas.redemption import RedeemBranch, RedeemIn, RedemptionOut
from app.services import access, audit, notifications
from app.services.codes import effective_status, normalize_code
from app.services.fees import calculate_split
from app.services.fraud import FLAG_LABELS, LIVE, flags_for
from app.services.launch_fees import rupees

OPEN = (RedemptionStatus.pending, RedemptionStatus.flagged)


def _ist(dt: datetime) -> str:
    return clock.to_ist(dt).strftime("%d %b %Y, %I:%M %p").replace(" 0", " ")


def normalize_bill_number(raw: str) -> str:
    return " ".join(raw.split()).upper()


def refund_deadline(r: Redemption, campaign: Campaign) -> datetime:
    return r.created_at + timedelta(days=campaign.refund_window_days)


# ---- fees -------------------------------------------------------------------------------------


def fees_charged(db: Session, campaign_id: uuid.UUID) -> int:
    total = db.scalar(
        select(func.coalesce(func.sum(Redemption.double_fee_paise), 0)).where(
            Redemption.campaign_id == campaign_id, Redemption.status.in_(LIVE)
        )
    )
    return int(total or 0)


def recompute_campaign_fees(db: Session, campaign: Campaign) -> None:
    """Re-apply the per-campaign fee cap deterministically.

    Verified bills are charged first, in verification order (verified_at, then redemption time),
    then open bills in redemption order, so a bill's fee is final once it's verified, unless an
    admin corrects or cancels one before it. Fees that are on an invoice never change. Refunded and
    rejected bills carry no NextBanyan fee.
    """
    rows = db.scalars(
        select(Redemption)
        .where(Redemption.campaign_id == campaign.id)
        .with_for_update(of=Redemption)
    ).all()
    invoiced = [r for r in rows if r.invoice_id is not None]
    verified = sorted(
        (r for r in rows if r.status == RedemptionStatus.verified and r.invoice_id is None),
        key=lambda r: (r.verified_at or r.created_at, r.created_at, str(r.id)),
    )
    open_ = sorted((r for r in rows if r.status in OPEN), key=lambda r: (r.created_at, str(r.id)))
    charged = sum(r.double_fee_paise for r in invoiced)
    for r in [*verified, *open_]:
        split = calculate_split(
            r.bill_amount_paise,
            r.commission_bps,
            campaign.double_fee_per_bill_paise,
            campaign.double_fee_cap_paise,
            charged,
            r.pricing_plan,
        )
        r.commission_paise = split.commission
        r.double_fee_paise = split.double_fee
        charged += split.double_fee
    for r in rows:
        if r.status in (RedemptionStatus.refunded, RedemptionStatus.rejected):
            r.double_fee_paise = 0


# ---- staff ------------------------------------------------------------------------------------


def branches_for(db: Session, user: User) -> list[RedeemBranch]:
    allowed = access.redeemable_branch_ids(db, user)
    stmt = (
        select(Branch, Business.name)
        .join(Business, Business.id == Branch.business_id)
        .where(Branch.is_active.is_(True), Business.status == BusinessStatus.active)
        .order_by(Business.name, Branch.name)
    )
    # Admins may redeem anywhere; cap the list so the picker stays usable.
    stmt = stmt.where(Branch.id.in_(allowed)) if allowed is not None else stmt.limit(200)
    return [
        RedeemBranch(
            id=b.id,
            name=b.name,
            business_id=b.business_id,
            business_name=name,
            locality_name=b.locality.name,
        )
        for b, name in db.execute(stmt).all()
    ]


def _find_code(db: Session, raw: str, *, lock: bool) -> OfferCode:
    text = normalize_code(raw)
    stmt = select(OfferCode).where(OfferCode.code == text)
    if lock:
        stmt = stmt.with_for_update(of=OfferCode)
    code = db.scalar(stmt) if text else None
    if code is None:
        raise AppError(
            404, "code_not_found", "We couldn't find that code. Check the letters and try again."
        )
    return code


def validate_code_at_branch(db: Session, code: OfferCode, branch: Branch) -> Campaign:
    status = effective_status(code)
    if status == CodeStatus.redeemed:
        when = f" on {_ist(code.redeemed_at)}" if code.redeemed_at else ""
        raise AppError(409, "code_used", f"This code was already used{when}.")
    if status == CodeStatus.expired:
        raise AppError(409, "code_expired", f"This code expired on {_ist(code.expires_at)}.")
    if status == CodeStatus.void:
        raise AppError(409, "code_void", "This code has been cancelled.")
    campaign = code.deal.campaign
    if branch.id not in campaign.branch_ids:
        names = db.scalars(select(Branch.name).where(Branch.id.in_(campaign.branch_ids))).all()
        raise AppError(
            409,
            "wrong_branch",
            f"This code is for {campaign.business.name}"
            + (f" ({', '.join(names)})" if names else "")
            + ", not this branch.",
        )
    if campaign.status == CampaignStatus.cancelled:
        raise AppError(409, "campaign_cancelled", "This offer was cancelled by the business.")
    if campaign.business.status == BusinessStatus.suspended:
        raise AppError(409, "business_suspended", "This business is suspended on NextBanyan.")
    return campaign


def lookup(db: Session, user: User, branch_id: uuid.UUID, raw_code: str) -> OfferCode:
    branch = access.assert_can_redeem_at(db, user, branch_id)
    code = _find_code(db, raw_code, lock=False)
    validate_code_at_branch(db, code, branch)
    return code


def redeem(db: Session, user: User, data: RedeemIn, ip: str | None) -> Redemption:
    branch = access.assert_can_redeem_at(db, user, data.branch_id)
    code = _find_code(db, data.code, lock=True)
    campaign = validate_code_at_branch(db, code, branch)
    # Serialise redemptions per campaign so the provisional fee respects the cap.
    db.execute(select(Campaign.id).where(Campaign.id == campaign.id).with_for_update())
    if campaign.min_bill_paise and data.bill_amount_paise < campaign.min_bill_paise:
        least = rupees(campaign.min_bill_paise)
        raise AppError(422, "bill_below_minimum", f"This offer needs a bill of at least {least}.")
    bill_number = normalize_bill_number(data.bill_number)
    duplicate = db.scalar(
        select(Redemption.id).where(
            Redemption.branch_id == branch.id,
            Redemption.bill_number == bill_number,
            Redemption.status != RedemptionStatus.rejected,
        )
    )
    if duplicate is not None:
        raise AppError(
            409,
            "duplicate_bill",
            f"Bill {bill_number} is already linked to a NextBanyan code at this branch.",
        )

    now = clock.now()
    deal = code.deal
    flags = flags_for(
        db,
        code=code,
        campaign=campaign,
        user=user,
        bill_amount_paise=data.bill_amount_paise,
        now=now,
    )
    split = calculate_split(
        data.bill_amount_paise,
        deal.commission_bps,
        campaign.double_fee_per_bill_paise,
        campaign.double_fee_cap_paise,
        fees_charged(db, campaign.id),
        branch.pricing_plan,
    )
    redemption = Redemption(
        code_id=code.id,
        deal_id=deal.id,
        campaign_id=campaign.id,
        branch_id=branch.id,
        redeemed_by_user_id=user.id,
        bill_number=bill_number,
        bill_amount_paise=data.bill_amount_paise,
        commission_bps=deal.commission_bps,
        commission_paise=split.commission,
        double_fee_paise=split.double_fee,
        pricing_plan=branch.pricing_plan,
        status=RedemptionStatus.flagged if flags else RedemptionStatus.pending,
        flag_reasons=flags,
    )
    code.status = CodeStatus.redeemed
    code.redeemed_at = now
    db.add(redemption)
    try:
        with db.begin_nested():
            db.flush()
    except IntegrityError as exc:
        raise AppError(
            409,
            "duplicate_bill",
            f"Bill {bill_number} is already linked to a NextBanyan code at this branch.",
        ) from exc
    audit.record(
        db,
        actor_id=user.id,
        action="redemption.created",
        entity_type="redemption",
        entity_id=redemption.id,
        data={
            "code": code.code,
            "bill_number": bill_number,
            "bill_amount_paise": data.bill_amount_paise,
            "status": redemption.status.value,
            "flags": flags,
        },
        ip=ip,
    )
    if flags:
        notifications.notify_admins(
            db,
            "redemption_flagged",
            f"Flagged redemption at {campaign.business.name}",
            f"{code.code}, bill {bill_number}: " + "; ".join(FLAG_LABELS.get(f, f) for f in flags),
            "/admin/bills?status=flagged",
        )
    return redemption


def _redemption_or_404(db: Session, redemption_id: uuid.UUID) -> Redemption:
    r = db.get(Redemption, redemption_id)
    if r is None:
        raise not_found("Redemption")
    return r


def get_for_redeemer(db: Session, user: User, redemption_id: uuid.UUID) -> Redemption:
    r = _redemption_or_404(db, redemption_id)
    allowed = access.redeemable_branch_ids(db, user)
    if allowed is not None and r.branch_id not in allowed:
        raise forbidden("This redemption isn't from your branch.")
    return r


def refund(
    db: Session, user: User, redemption_id: uuid.UUID, note: str | None, ip: str | None
) -> Redemption:
    r = get_for_redeemer(db, user, redemption_id)
    campaign = r.deal.campaign
    if r.status not in OPEN:
        raise AppError(
            409, "not_refundable", "Only bills that haven't been verified can be marked refunded."
        )
    if clock.now() >= refund_deadline(r, campaign):
        raise AppError(
            409,
            "refund_window_closed",
            f"The refund window for this bill closed on {_ist(refund_deadline(r, campaign))}.",
        )
    old = r.status
    r.status = RedemptionStatus.refunded
    r.refunded_at = clock.now()
    r.double_fee_paise = 0
    if note:
        r.notes = note
    recompute_campaign_fees(db, campaign)
    audit.record(
        db,
        actor_id=user.id,
        action="redemption.refunded",
        entity_type="redemption",
        entity_id=r.id,
        data={"old": old.value, "note": note},
        ip=ip,
    )
    return r


def review(
    db: Session,
    admin: User,
    redemption_id: uuid.UUID,
    decision: str,
    note: str | None,
    ip: str | None,
) -> Redemption:
    """Admin decision on a flagged redemption. Approving clears the flag: the bill is verified now
    if its refund window has passed, otherwise it becomes pending and the job verifies it later."""
    r = _redemption_or_404(db, redemption_id)
    if r.status != RedemptionStatus.flagged:
        raise AppError(409, "not_flagged", "Only flagged redemptions can be reviewed.")
    campaign = r.deal.campaign
    now = clock.now()
    r.reviewed_by_user_id = admin.id
    if note:
        r.notes = note
    if decision == "approve":
        if now >= refund_deadline(r, campaign):
            r.status = RedemptionStatus.verified
            r.verified_at = now
        else:
            r.status = RedemptionStatus.pending
        action = "redemption.approved"
    else:
        r.status = RedemptionStatus.rejected
        r.rejected_at = now
        r.double_fee_paise = 0
        action = "redemption.rejected"
        notifications.notify(
            db,
            campaign.business.owner_user_id,
            "redemption_rejected",
            f"Bill {r.bill_number} was rejected after review",
            note or "It won't count toward commission or NextBanyan fees.",
            f"/app/campaigns/{campaign.id}",
        )
    recompute_campaign_fees(db, campaign)
    audit.record(
        db,
        actor_id=admin.id,
        action=action,
        entity_type="redemption",
        entity_id=r.id,
        data={"status": r.status.value, "flags": list(r.flag_reasons), "note": note},
        ip=ip,
    )
    return r


def _lock_to_change(db: Session, redemption_id: uuid.UUID) -> Redemption:
    r = access.lock_row(db, _redemption_or_404(db, redemption_id))
    if r.invoice_id is not None:
        raise conflict("This bill is on an invoice. Cancel that invoice first.", code="invoiced")
    if r.status in (RedemptionStatus.refunded, RedemptionStatus.rejected):
        raise conflict("This bill doesn't count, so there's nothing to change.", code="bill_closed")
    return r


def _tell_both(db: Session, r: Redemption, title: str, body: str) -> None:
    campaign = r.deal.campaign
    for user_id, link in (
        (campaign.business.owner_user_id, f"/app/campaigns/{campaign.id}"),
        (r.deal.influencer.user_id, f"/app/deals/{r.deal_id}"),
    ):
        notifications.notify(db, user_id, "bill_changed", title, body, link)


def correct(
    db: Session, admin: User, redemption_id: uuid.UUID, data: BillCorrection, ip: str | None
) -> Redemption:
    """An admin fixes a typing mistake, also after the bill was verified."""
    r = _lock_to_change(db, redemption_id)
    old_number = r.bill_number
    values: dict[str, Any] = {}
    if data.bill_amount_paise is not None:
        values["bill_amount_paise"] = data.bill_amount_paise
    if data.bill_number is not None:
        values["bill_number"] = normalize_bill_number(data.bill_number)
    changed = audit.changes({k: getattr(r, k) for k in values}, values)
    if not changed:
        raise conflict("The bill already says that.", code="nothing_changed")
    for field, value in values.items():
        setattr(r, field, value)
    try:
        with db.begin_nested():
            db.flush()
    except IntegrityError as exc:
        raise conflict(
            f"Bill {values.get('bill_number')} is already linked to a code at this branch.",
            code="duplicate_bill",
        ) from exc
    recompute_campaign_fees(db, r.deal.campaign)
    audit.record(
        db,
        actor_id=admin.id,
        action="redemption.corrected",
        entity_type="redemption",
        entity_id=r.id,
        data={**changed, "reason": data.reason},
        ip=ip,
    )
    _tell_both(
        db,
        r,
        f"We corrected bill {old_number}",
        f"It's now bill {r.bill_number} of {rupees(r.bill_amount_paise)}, with "
        f"{rupees(r.commission_paise)} commission. {data.reason}",
    )
    return r


def cancel(
    db: Session, admin: User, redemption_id: uuid.UUID, reason: str, ip: str | None
) -> Redemption:
    """An admin takes out a bill that shouldn't count, also after it was verified."""
    r = _lock_to_change(db, redemption_id)
    old = r.status
    r.status = RedemptionStatus.rejected
    r.rejected_at = clock.now()
    r.verified_at = None
    r.reviewed_by_user_id = admin.id
    r.notes = reason
    recompute_campaign_fees(db, r.deal.campaign)
    audit.record(
        db,
        actor_id=admin.id,
        action="redemption.cancelled",
        entity_type="redemption",
        entity_id=r.id,
        data={"was": old, "reason": reason},
        ip=ip,
    )
    _tell_both(
        db,
        r,
        f"We cancelled bill {r.bill_number}",
        f"It no longer counts toward commission or fees. {reason}",
    )
    return r


def today_at_branch(db: Session, user: User, branch_id: uuid.UUID) -> list[Redemption]:
    allowed = access.redeemable_branch_ids(db, user)
    if allowed is not None and branch_id not in allowed:
        raise forbidden("You can't see redemptions for this branch.")
    start, end = clock.ist_today_bounds()
    return list(
        db.scalars(
            select(Redemption)
            .where(
                Redemption.branch_id == branch_id,
                Redemption.created_at >= start,
                Redemption.created_at < end,
            )
            .order_by(Redemption.created_at.desc())
        )
    )


def redemption_out(db: Session, r: Redemption) -> RedemptionOut:
    campaign = r.deal.campaign
    redeemer = db.get(User, r.redeemed_by_user_id)
    deadline = refund_deadline(r, campaign)
    return RedemptionOut(
        id=r.id,
        code=r.code.code,
        deal_id=r.deal_id,
        campaign_id=r.campaign_id,
        campaign_title=campaign.title,
        business_name=campaign.business.name,
        branch_id=r.branch_id,
        branch_name=r.branch.name,
        influencer_handle=r.deal.influencer.handle,
        redeemed_by_name=redeemer.full_name if redeemer else None,
        bill_number=r.bill_number,
        bill_amount_paise=r.bill_amount_paise,
        commission_bps=r.commission_bps,
        commission_paise=r.commission_paise,
        double_fee_paise=r.double_fee_paise,
        pricing_plan=r.pricing_plan,
        status=r.status,
        flag_reasons=list(r.flag_reasons),
        code_issued_at=r.code.issued_at,
        created_at=r.created_at,
        verified_at=r.verified_at,
        refunded_at=r.refunded_at,
        rejected_at=r.rejected_at,
        refund_deadline=deadline,
        can_refund=r.status in OPEN and clock.now() < deadline,
        notes=r.notes,
    )
