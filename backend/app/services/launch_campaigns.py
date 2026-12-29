"""Launch Campaigns: create, edit, launch, complete, cancel and serialise (LocalPulse brief §2–§6).

A draft can be replaced whole. Launching needs the brand's declarations (rights to the promotional
material, no misleading claims, ads labelled) and a plan within budget; it then sends offers to the
best-matching pages. After launch the brand can add pages and edit the brief, but never cut a line
below the pages already booked on it.
"""

import uuid
from collections import defaultdict
from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import AppError, conflict, forbidden
from app.models import (
    Business,
    City,
    LaunchBooking,
    LaunchCampaign,
    LaunchLedgerEntry,
    LaunchLine,
    LaunchPayout,
    LaunchWave,
    User,
)
from app.models.enums import (
    BOOKING_COMMITTED,
    BOOKING_DELIVERED,
    BOOKING_IN_PROGRESS,
    AccountType,
    BonusStatus,
    BookingStatus,
    BusinessStatus,
    LaunchStatus,
    LedgerKind,
    Role,
)
from app.schemas.common import PageParams
from app.schemas.geo import CityOut
from app.schemas.launch import (
    BookingCounts,
    LaunchCampaignIn,
    LaunchCampaignListItem,
    LaunchCampaignOut,
    LaunchCampaignUpdate,
    LedgerIn,
    LedgerOut,
    LineAdd,
    LineOut,
    PlanOut,
    SpendOut,
    WaveOut,
)
from app.services import (
    access,
    audit,
    launch_bookings,
    launch_invoices,
    notifications,
    platform_settings,
    razorpay,
)
from app.services.launch_fees import PlanLine, charge_for, plan_totals, rupees
from app.services.launch_templates import (
    ACCOUNT_TYPE_LABELS,
    AD_DISCLOSURE_RULE,
    TEMPLATES,
    bonus_condition,
)

WAVE_MIN_LEAD = launch_bookings.OFFER_MIN_LEAD
OPEN = (LaunchStatus.draft, LaunchStatus.active)


# ---- validation ------------------------------------------------------------------------------


def _resolve_business(db: Session, actor: User, business_id: uuid.UUID | None) -> Business:
    if actor.role == Role.admin:
        business = db.get(Business, business_id) if business_id else None
        if business is None:
            raise AppError(422, "validation_error", "Choose the brand this campaign is for.")
        return business
    business = access.my_business(db, actor)
    if business_id is not None and business_id != business.id:
        raise forbidden("You can only create campaigns for your own business.")
    return business


def _validate_targets(db: Session, city_ids: list[uuid.UUID], states: list[str]) -> None:
    if city_ids:
        found = set(db.scalars(select(City.id).where(City.id.in_(city_ids))))
        if found != set(city_ids):
            raise AppError(422, "validation_error", "Choose target cities from the list.")
    if states:
        known = set(db.scalars(select(City.state).distinct()))
        unknown = sorted(set(states) - known)
        if unknown:
            raise AppError(422, "validation_error", f"Unknown state: {', '.join(unknown)}.")


def _plan(campaign: LaunchCampaign) -> PlanOut:
    totals = plan_totals(
        (
            PlanLine(line.pages_needed, line.base_paise, line.bonus_paise, line.is_design)
            for line in campaign.lines
        ),
        campaign.fee_bps,
    )
    return PlanOut.model_validate(totals, from_attributes=True)


def _require_within_budget(campaign: LaunchCampaign) -> None:
    plan = _plan(campaign)
    if plan.total_paise > campaign.budget_paise:
        raise AppError(
            409,
            "over_budget",
            f"The plan's cap is {rupees(plan.total_paise)}, above the "
            f"{rupees(campaign.budget_paise)} budget. Remove pages or raise the budget.",
            {"plan_total_paise": plan.total_paise, "budget_paise": campaign.budget_paise},
        )


def _apply(db: Session, campaign: LaunchCampaign, data: LaunchCampaignIn) -> None:
    _validate_targets(db, data.target_city_ids, data.target_states)
    campaign.title = data.title
    campaign.industry = data.industry
    campaign.objective = data.objective
    campaign.brief = data.brief
    campaign.deliverables = data.deliverables
    campaign.dos_and_donts = data.dos_and_donts
    campaign.destination_url = data.destination_url
    campaign.target_city_ids = list(dict.fromkeys(data.target_city_ids))
    campaign.target_states = list(dict.fromkeys(data.target_states))
    campaign.target_age_brackets = [b.value for b in dict.fromkeys(data.target_age_brackets)]
    campaign.languages = [lang.value for lang in dict.fromkeys(data.languages)]
    campaign.max_content_rating = data.max_content_rating
    campaign.launch_date = data.launch_date
    campaign.budget_paise = data.budget_paise
    campaign.bonus_metric = data.bonus_metric
    campaign.bonus_threshold = data.bonus_threshold if data.bonus_metric.value != "none" else None
    campaign.bonus_window_hours = data.bonus_window_hours
    campaign.result_label = data.result_label


def _set_plan(db: Session, campaign: LaunchCampaign, data: LaunchCampaignIn) -> None:
    # Delete the old plan first (lines before waves) so positions can be reused.
    campaign.lines.clear()
    db.flush()
    campaign.waves.clear()
    db.flush()
    waves = [
        LaunchWave(
            position=i,
            name=w.name,
            brief=w.brief,
            publish_from=w.publish_from,
            publish_until=w.publish_until,
        )
        for i, w in enumerate(data.waves)
    ]
    campaign.waves.extend(waves)
    db.flush()
    campaign.lines.extend(
        LaunchLine(
            campaign_id=campaign.id,
            wave_id=waves[line.wave].id,
            account_type=line.account_type,
            pages_needed=line.pages_needed,
            base_paise=line.base_paise,
            bonus_paise=line.bonus_paise,
        )
        for line in data.lines
    )
    db.flush()
    db.refresh(campaign)


# ---- actions ---------------------------------------------------------------------------------


def create(db: Session, actor: User, data: LaunchCampaignIn, ip: str | None) -> LaunchCampaign:
    business = _resolve_business(db, actor, data.business_id)
    if business.status == BusinessStatus.suspended:
        raise AppError(409, "business_suspended", "This business is suspended.")
    settings = platform_settings.get_all(db)
    campaign = LaunchCampaign(
        business_id=business.id,
        created_by_user_id=actor.id,
        is_managed=actor.role == Role.admin,
        # Copied now, so later settings changes never alter this campaign.
        fee_bps=settings["launch_fee_bps"],
        offer_expiry_hours=settings["launch_offer_expiry_hours"],
        status=LaunchStatus.draft,
    )
    _apply(db, campaign, data)
    db.add(campaign)
    db.flush()
    _set_plan(db, campaign, data)
    audit.record(
        db,
        actor_id=actor.id,
        action="launch.created",
        entity_type="launch_campaign",
        entity_id=campaign.id,
        data={
            "title": campaign.title,
            "managed": campaign.is_managed,
            "budget_paise": data.budget_paise,
        },
        ip=ip,
    )
    return campaign


def replace_draft(
    db: Session, campaign: LaunchCampaign, data: LaunchCampaignIn, actor: User, ip: str | None
) -> LaunchCampaign:
    if campaign.status != LaunchStatus.draft:
        raise AppError(409, "not_draft", "Only drafts can be changed this way.")
    _apply(db, campaign, data)
    _set_plan(db, campaign, data)
    audit.record(
        db,
        actor_id=actor.id,
        action="launch.updated",
        entity_type="launch_campaign",
        entity_id=campaign.id,
        data={"draft": True},
        ip=ip,
    )
    return campaign


def update(
    db: Session, campaign: LaunchCampaign, data: LaunchCampaignUpdate, actor: User, ip: str | None
) -> LaunchCampaign:
    if campaign.status not in OPEN:
        raise AppError(409, "campaign_closed", "Finished campaigns can't be edited.")
    changes = data.model_dump(exclude_unset=True)
    clearing_link = "destination_url" in changes and not changes["destination_url"]
    if clearing_link and campaign.bonus_metric.value == "link_clicks":
        raise AppError(422, "validation_error", "The bonus counts link clicks, so keep a link.")
    for field, value in changes.items():
        if value is None and field != "destination_url" and field != "dos_and_donts":
            continue
        setattr(campaign, field, value)
    if "budget_paise" in changes and campaign.status == LaunchStatus.active:
        _require_within_budget(campaign)
    audit.record(
        db,
        actor_id=actor.id,
        action="launch.updated",
        entity_type="launch_campaign",
        entity_id=campaign.id,
        data={
            k: v for k, v in changes.items() if k in ("title", "budget_paise", "destination_url")
        },
        ip=ip,
    )
    return campaign


def _require_time_for_designs(wave: LaunchWave, now: datetime) -> None:
    if wave.publish_from - launch_bookings.DESIGN_MIN_LEAD <= now:
        raise AppError(
            409,
            "too_late_for_designs",
            f"Designs must be ready before posting starts, and “{wave.name}” starts "
            f"{launch_bookings.when(wave.publish_from)}. Move the wave later or leave out the "
            "designers.",
        )


def _plan_size(plan: PlanOut) -> str:
    counts = ((plan.pages, "page"), (plan.designs, "design"))
    return " and ".join(f"{n} {what}{'' if n == 1 else 's'}" for n, what in counts if n)


def launch(db: Session, campaign: LaunchCampaign, actor: User, ip: str | None) -> int:
    """Draft → active, then offers go to the best-matching pages. Returns offers sent."""
    if campaign.status != LaunchStatus.draft:
        raise AppError(409, "invalid_transition", "Only drafts can be launched.")
    if campaign.business.status == BusinessStatus.suspended:
        raise AppError(409, "business_suspended", "This business is suspended.")
    _require_within_budget(campaign)
    now = clock.now()
    for wave in campaign.waves:
        if wave.publish_until - WAVE_MIN_LEAD <= now:
            raise AppError(
                409,
                "wave_past",
                f"The posting window for “{wave.name}” has passed or closes too soon. "
                "Move it later.",
            )
    for line in campaign.lines:
        if line.is_design:
            _require_time_for_designs(line.wave, now)
    campaign.status = LaunchStatus.active
    campaign.declarations_accepted_at = now
    campaign.launched_at = now
    db.flush()
    sent = launch_bookings.fill_campaign(db, campaign, actor)
    plan = _plan(campaign)
    audit.record(
        db,
        actor_id=actor.id,
        action="launch.launched",
        entity_type="launch_campaign",
        entity_id=campaign.id,
        data={"offers_sent": sent, "plan_total_paise": plan.total_paise},
        ip=ip,
    )
    notifications.notify_admins(
        db,
        "launch_live",
        f"Launch campaign live: {campaign.title}",
        f"{campaign.business.name} · {_plan_size(plan)} · cap {rupees(plan.total_paise)}. "
        "Record the brand's payment when it arrives.",
        f"/admin/launch/{campaign.id}",
    )
    return sent


def complete(db: Session, campaign: LaunchCampaign, actor: User, ip: str | None) -> LaunchCampaign:
    if campaign.status != LaunchStatus.active:
        raise AppError(409, "invalid_transition", "Only running campaigns can be completed.")
    in_progress = db.scalar(
        select(func.count())
        .select_from(LaunchBooking)
        .where(
            LaunchBooking.campaign_id == campaign.id,
            LaunchBooking.status.in_(BOOKING_IN_PROGRESS),
        )
    )
    if in_progress:
        raise AppError(
            409,
            "bookings_in_progress",
            f"{in_progress} booking{'s are' if in_progress != 1 else ' is'} still in progress. "
            "Wait for them, or ask the NextBanyan team to cancel ones that won't deliver.",
        )
    launch_bookings.close_for_campaign(db, campaign, actor, cancelling=False)
    campaign.status = LaunchStatus.completed
    campaign.completed_at = clock.now()
    audit.record(
        db,
        actor_id=actor.id,
        action="launch.completed",
        entity_type="launch_campaign",
        entity_id=campaign.id,
        ip=ip,
    )
    _notify_closing_money(db, campaign)
    return campaign


def _notify_closing_money(db: Session, campaign: LaunchCampaign) -> None:
    """When a campaign ends: remind the team to invoice finished work and refund what's unspent."""
    db.flush()
    spend = spend_out(db, campaign)
    link = f"/admin/launch/{campaign.id}"
    if spend.uninvoiced_paise > 0:
        notifications.notify_admins(
            db,
            "launch_invoice_due",
            f"Create the invoice: {campaign.title}",
            f"{rupees(spend.uninvoiced_paise)} of finished work isn't on an invoice yet.",
            link,
        )
    if spend.balance_paise > 0:
        notifications.notify_admins(
            db,
            "launch_refund_due",
            f"Refund unspent budget: {campaign.title}",
            f"{rupees(spend.balance_paise)} of the brand's payment wasn't used.",
            link,
        )


def cancel(db: Session, campaign: LaunchCampaign, actor: User, ip: str | None) -> LaunchCampaign:
    if campaign.status not in OPEN:
        raise AppError(409, "invalid_transition", "This campaign has already finished.")
    launch_bookings.close_for_campaign(db, campaign, actor, cancelling=True)
    campaign.status = LaunchStatus.cancelled
    campaign.cancelled_at = clock.now()
    audit.record(
        db,
        actor_id=actor.id,
        action="launch.cancelled",
        entity_type="launch_campaign",
        entity_id=campaign.id,
        ip=ip,
    )
    _notify_closing_money(db, campaign)
    return campaign


def add_line(
    db: Session, campaign: LaunchCampaign, data: LineAdd, actor: User, ip: str | None
) -> LaunchLine:
    if campaign.status not in OPEN:
        raise AppError(409, "campaign_closed", "This campaign has finished.")
    wave = next((w for w in campaign.waves if w.id == data.wave_id), None)
    if wave is None:
        raise AppError(422, "validation_error", "Choose one of this campaign's waves.")
    if campaign.bonus_metric.value == "none" and data.bonus_paise:
        raise AppError(422, "validation_error", "This campaign has no bonus condition.")
    if campaign.status == LaunchStatus.active and wave.publish_until - WAVE_MIN_LEAD <= clock.now():
        raise AppError(409, "wave_closed", f"It's too late to add pages to {wave.name}.")
    if campaign.status == LaunchStatus.active and data.account_type == AccountType.designer:
        _require_time_for_designs(wave, clock.now())
    line = LaunchLine(
        campaign_id=campaign.id,
        wave_id=wave.id,
        account_type=data.account_type,
        pages_needed=data.pages_needed,
        base_paise=data.base_paise,
        bonus_paise=data.bonus_paise,
    )
    campaign.lines.append(line)
    db.flush()
    _require_within_budget(campaign)
    audit.record(
        db,
        actor_id=actor.id,
        action="launch.line_added",
        entity_type="launch_campaign",
        entity_id=campaign.id,
        data={"account_type": line.account_type.value, "pages": line.pages_needed},
        ip=ip,
    )
    launch_bookings.fill_line(db, campaign, line, actor)
    return line


def update_line(
    db: Session, line: LaunchLine, pages_needed: int, actor: User, ip: str | None
) -> LaunchLine:
    campaign = db.get(LaunchCampaign, line.campaign_id)
    assert campaign is not None
    if campaign.status not in OPEN:
        raise AppError(409, "campaign_closed", "This campaign has finished.")
    live = launch_bookings.live_count(db, line)
    if pages_needed < live:
        raise AppError(
            409,
            "below_booked",
            f"{live} pages already hold a slot on this line, so it can't go below {live}.",
        )
    old = line.pages_needed
    line.pages_needed = pages_needed
    db.flush()
    _require_within_budget(campaign)
    audit.record(
        db,
        actor_id=actor.id,
        action="launch.line_updated",
        entity_type="launch_campaign",
        entity_id=campaign.id,
        data={"line": str(line.id), "old": old, "new": pages_needed},
        ip=ip,
    )
    if pages_needed > old:
        launch_bookings.fill_line(db, campaign, line, actor)
    return line


def line_for(db: Session, campaign: LaunchCampaign, line_id: uuid.UUID) -> LaunchLine:
    line = db.get(LaunchLine, line_id)
    if line is None or line.campaign_id != campaign.id:
        raise AppError(404, "not_found", "Line not found.")
    return line


# ---- money -----------------------------------------------------------------------------------


def add_ledger_entry(
    db: Session, campaign: LaunchCampaign, data: LedgerIn, actor: User, ip: str | None
) -> LaunchLedgerEntry:
    if actor.role != Role.admin:
        raise forbidden("The NextBanyan team records campaign payments.")
    if data.kind == LedgerKind.refund:
        spend = spend_out(db, campaign)
        if data.amount_paise > spend.balance_paise:
            raise conflict(
                f"Only {rupees(max(spend.balance_paise, 0))} of the brand's payment is unspent.",
                code="refund_too_large",
            )
    return record_entry(db, campaign, data, actor, ip)


def record_entry(
    db: Session, campaign: LaunchCampaign, data: LedgerIn, actor: User, ip: str | None
) -> LaunchLedgerEntry:
    """Books money on the campaign, tells the brand, and marks invoices paid that it covers."""
    entry = LaunchLedgerEntry(
        campaign_id=campaign.id,
        kind=data.kind,
        amount_paise=data.amount_paise,
        reference=data.reference,
        received_at=data.received_at or clock.now(),
        recorded_by_user_id=actor.id,
        note=data.note,
    )
    db.add(entry)
    db.flush()
    audit.record(
        db,
        actor_id=actor.id,
        action=f"launch.{data.kind.value}_recorded",
        entity_type="launch_campaign",
        entity_id=campaign.id,
        data={"amount_paise": data.amount_paise, "reference": data.reference},
        ip=ip,
    )
    title = (
        f"NextBanyan received {rupees(entry.amount_paise)} for {campaign.title}"
        if data.kind == LedgerKind.funding
        else f"NextBanyan refunded {rupees(entry.amount_paise)} for {campaign.title}"
    )
    for uid in launch_bookings.brand_recipients(campaign):
        notifications.notify(
            db,
            uid,
            f"launch_{data.kind.value}",
            title,
            f"Ref {entry.reference}",
            f"/app/launch/{campaign.id}",
        )
    launch_invoices.settle(db, campaign.id, clock.now())
    return entry


def ledger_out(db: Session, campaign: LaunchCampaign) -> list[LedgerOut]:
    entries = db.scalars(
        select(LaunchLedgerEntry)
        .where(LaunchLedgerEntry.campaign_id == campaign.id)
        .order_by(LaunchLedgerEntry.received_at)
    )
    return [
        LedgerOut(
            id=e.id,
            kind=e.kind,
            amount_paise=e.amount_paise,
            reference=e.reference,
            received_at=e.received_at,
            note=e.note,
            created_at=e.created_at,
        )
        for e in entries
    ]


def _tax_bps(db: Session) -> int:
    return platform_settings.get(db, "invoice_tax_bps")


def cap_with_tax(db: Session, campaign: LaunchCampaign) -> int:
    """The most the brand can pay for this campaign: the plan's cap plus tax at today's rate."""
    cap = _plan(campaign).total_paise
    return cap + launch_invoices.tax_on(cap, _tax_bps(db))


def payable_paise(db: Session, campaign: LaunchCampaign) -> int:
    """The most the brand can pay online now: the rest of the plan while the campaign is open, or
    what it owes for finished work, whichever is more."""
    spend = spend_out(db, campaign)
    rest = cap_with_tax(db, campaign) - spend.funded_paise if campaign.status in OPEN else 0
    return max(rest, -spend.balance_paise, 0)


def earned_creator_paise(booking: LaunchBooking) -> int:
    """What a booking has earned so far: the base once delivered, plus an earned bonus."""
    if booking.status not in BOOKING_DELIVERED:
        return 0
    bonus = booking.bonus_paise if booking.bonus_status == BonusStatus.earned else 0
    return booking.base_paise + bonus


def spend_out(db: Session, campaign: LaunchCampaign) -> SpendOut:
    bookings = db.scalars(
        select(LaunchBooking).where(
            LaunchBooking.campaign_id == campaign.id,
            LaunchBooking.status.in_(BOOKING_COMMITTED),
        )
    ).all()
    committed = sum(
        b.base_paise + (0 if b.bonus_status == BonusStatus.missed else b.bonus_paise)
        for b in bookings
    )
    earned = sum(earned_creator_paise(b) for b in bookings)
    charge = charge_for(earned, campaign.fee_bps)
    paid = (
        db.scalar(
            select(func.coalesce(func.sum(LaunchPayout.amount_paise), 0))
            .join(LaunchBooking, LaunchBooking.id == LaunchPayout.booking_id)
            .where(LaunchBooking.campaign_id == campaign.id)
        )
        or 0
    )
    funded, refunded = launch_invoices.net_funding(db, campaign.id)
    invoiced = launch_invoices.invoiced(db, campaign.id)
    uninvoiced = max(0, charge.total_paise - invoiced.subtotal_paise)
    # Tax still to come on finished work is set aside, so it's never refunded by mistake.
    tax = invoiced.tax_paise + launch_invoices.tax_on(uninvoiced, _tax_bps(db))
    return SpendOut(
        committed_creator_paise=committed,
        earned_creator_paise=charge.creator_paise,
        earned_fee_paise=charge.fee_paise,
        earned_total_paise=charge.total_paise,
        paid_out_paise=int(paid),
        funded_paise=funded,
        refunded_paise=refunded,
        tax_paise=tax,
        invoiced_paise=invoiced.subtotal_paise,
        uninvoiced_paise=uninvoiced,
        balance_paise=funded - charge.total_paise - tax,
    )


# ---- serialisation ---------------------------------------------------------------------------


def _line_counts(db: Session, campaign_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict[str, int]]:
    """line_id → {status: count}."""
    counts: dict[uuid.UUID, dict[str, int]] = defaultdict(dict)
    if not campaign_ids:
        return counts
    rows = db.execute(
        select(LaunchBooking.line_id, LaunchBooking.status, func.count())
        .where(LaunchBooking.campaign_id.in_(campaign_ids))
        .group_by(LaunchBooking.line_id, LaunchBooking.status)
    ).all()
    for line_id, status, n in rows:
        counts[line_id][BookingStatus(status).value] = n
    return counts


def _line_out(line: LaunchLine, by_status: dict[str, int]) -> LineOut:
    offered = by_status.get("offered", 0)
    committed = sum(by_status.get(s.value, 0) for s in BOOKING_COMMITTED)
    delivered = sum(by_status.get(s.value, 0) for s in BOOKING_DELIVERED)
    return LineOut(
        id=line.id,
        wave_id=line.wave_id,
        account_type=line.account_type,
        label=ACCOUNT_TYPE_LABELS[line.account_type],
        pages_needed=line.pages_needed,
        base_paise=line.base_paise,
        bonus_paise=line.bonus_paise,
        offered=offered,
        committed=committed,
        delivered=delivered,
        open_slots=max(0, line.pages_needed - offered - committed),
    )


def _window(campaign: LaunchCampaign) -> tuple[datetime, datetime]:
    starts = min((w.publish_from for w in campaign.waves), default=campaign.created_at)
    ends = max((w.publish_until for w in campaign.waves), default=campaign.created_at)
    return starts, ends


def campaign_out(db: Session, campaign: LaunchCampaign) -> LaunchCampaignOut:
    counts_by_line = _line_counts(db, [campaign.id])
    lines = [_line_out(line, counts_by_line.get(line.id, {})) for line in campaign.lines]
    totals: dict[str, int] = defaultdict(int)
    for by_status in counts_by_line.values():
        for status, n in by_status.items():
            totals[status] += n
    counts = BookingCounts(
        offered=totals["offered"],
        in_progress=sum(totals[s.value] for s in BOOKING_IN_PROGRESS),
        delivered=sum(totals[s.value] for s in BOOKING_DELIVERED),
        declined=totals["declined"],
        expired=totals["expired"],
        withdrawn=totals["withdrawn"],
        cancelled=totals["cancelled"],
    )
    cities = (
        db.scalars(select(City).where(City.id.in_(campaign.target_city_ids)).order_by(City.name))
        if campaign.target_city_ids
        else []
    )
    starts, ends = _window(campaign)
    template = TEMPLATES[campaign.industry]
    return LaunchCampaignOut(
        id=campaign.id,
        business_id=campaign.business_id,
        business_name=campaign.business.name,
        is_managed=campaign.is_managed,
        title=campaign.title,
        industry=campaign.industry,
        objective=campaign.objective,
        brief=campaign.brief,
        deliverables=campaign.deliverables,
        dos_and_donts=campaign.dos_and_donts,
        destination_url=campaign.destination_url,
        target_cities=[CityOut.model_validate(c) for c in cities],
        target_states=list(campaign.target_states),
        target_age_brackets=list(campaign.target_age_brackets),
        languages=list(campaign.languages),
        max_content_rating=campaign.max_content_rating,
        launch_date=campaign.launch_date,
        budget_paise=campaign.budget_paise,
        fee_bps=campaign.fee_bps,
        offer_expiry_hours=campaign.offer_expiry_hours,
        bonus_metric=campaign.bonus_metric,
        bonus_threshold=campaign.bonus_threshold,
        bonus_window_hours=campaign.bonus_window_hours,
        result_label=campaign.result_label,
        bonus_condition=bonus_condition(
            campaign.bonus_metric,
            campaign.bonus_threshold,
            campaign.bonus_window_hours,
            campaign.result_label,
        ),
        guidelines=[*template.guidelines, AD_DISCLOSURE_RULE],
        status=campaign.status,
        declarations_accepted_at=campaign.declarations_accepted_at,
        launched_at=campaign.launched_at,
        completed_at=campaign.completed_at,
        cancelled_at=campaign.cancelled_at,
        starts_at=starts,
        ends_at=ends,
        created_at=campaign.created_at,
        updated_at=campaign.updated_at,
        waves=[
            WaveOut(
                id=w.id,
                position=w.position,
                name=w.name,
                brief=w.brief,
                publish_from=w.publish_from,
                publish_until=w.publish_until,
            )
            for w in campaign.waves
        ],
        lines=lines,
        plan=_plan(campaign),
        tax_bps=_tax_bps(db),
        spend=spend_out(db, campaign),
        payable_online_paise=payable_paise(db, campaign) if razorpay.takes_payments() else 0,
        counts=counts,
    )


def list_campaigns(
    db: Session,
    user: User,
    params: PageParams,
    status: LaunchStatus | None,
    business_id: uuid.UUID | None,
    q: str | None,
) -> tuple[list[LaunchCampaignListItem], int]:
    stmt = select(LaunchCampaign).join(Business, Business.id == LaunchCampaign.business_id)
    if user.role != Role.admin:
        stmt = stmt.where(Business.owner_user_id == user.id)
    if business_id is not None:
        stmt = stmt.where(LaunchCampaign.business_id == business_id)
    if status is not None:
        stmt = stmt.where(LaunchCampaign.status == status)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(LaunchCampaign.title.ilike(like), Business.name.ilike(like)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    campaigns = list(
        db.scalars(
            stmt.order_by(LaunchCampaign.created_at.desc())
            .limit(params.page_size)
            .offset(params.offset)
        ).unique()
    )
    counts = _line_counts(db, [c.id for c in campaigns])
    items = []
    for c in campaigns:
        committed = sum(
            n
            for line in c.lines
            if not line.is_design
            for status_value, n in counts.get(line.id, {}).items()
            if BookingStatus(status_value) in BOOKING_COMMITTED
        )
        starts, ends = _window(c)
        items.append(
            LaunchCampaignListItem(
                id=c.id,
                title=c.title,
                business_id=c.business_id,
                business_name=c.business.name,
                industry=c.industry,
                status=c.status,
                is_managed=c.is_managed,
                budget_paise=c.budget_paise,
                plan_total_paise=_plan(c).total_paise,
                pages_needed=sum(line.pages_needed for line in c.lines if not line.is_design),
                pages_committed=committed,
                starts_at=starts,
                ends_at=ends,
                created_at=c.created_at,
            )
        )
    return items, total
