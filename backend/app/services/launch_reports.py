"""Launch Campaign results (brief §7④), the NextBanyan team's work queue and page earnings.

Results count only what was delivered: a page's cost is its earned fee (base once verified, bonus
once earned) plus NextBanyan's fee on it. "Results" are what the campaign measures: valid link
clicks, brand-confirmed conversions, or views when there's nothing else to count. Designs count as
cost, not as posts: they're listed on their own.

Views and reach are added up page by page. Followers overlap between pages, so the sums are not the
number of unique people reached, and the dashboard says so.
"""

import uuid
from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from app.core import clock
from app.models import (
    LaunchBooking,
    LaunchCampaign,
    LaunchClick,
    LaunchPayout,
    LaunchSubmission,
    LaunchWave,
)
from app.models.enums import (
    BOOKING_COMMITTED,
    BOOKING_DELIVERED,
    BonusMetric,
    BonusStatus,
    BookingStatus,
    LaunchStatus,
    PayoutKind,
)
from app.schemas.launch import (
    DailyClicks,
    DesignResult,
    FundingItem,
    InvoiceDueItem,
    LaunchEarnings,
    LaunchEarningsRow,
    LaunchQueue,
    LaunchReport,
    PageResult,
    QueueItem,
    WaveResult,
)
from app.services import launch_tracking
from app.services.launch_bookings import page_brief
from app.services.launch_campaigns import _plan, cap_with_tax, earned_creator_paise, spend_out
from app.services.launch_fees import charge_for, fee_for

OVERLAP_NOTE = (
    "Views and reach are added up page by page. The same person can follow several pages, so "
    "these totals are not the number of unique people reached."
)
BEST_PAGES = 5
MAX_DAILY_DAYS = 60


def _div_half_up(num: int, den: int) -> int:
    return (2 * num + den) // (2 * den)


def result_kind(campaign: LaunchCampaign) -> tuple[str, str]:
    """('clicks' | 'conversions' | 'views', label shown to people)."""
    if campaign.bonus_metric == BonusMetric.conversions:
        return "conversions", campaign.result_label or "confirmed results"
    if campaign.bonus_metric == BonusMetric.link_clicks or campaign.destination_url:
        return "clicks", campaign.result_label or "valid link clicks"
    return "views", "views"


def _results(kind: str, clicks: int, b: LaunchBooking) -> int:
    if kind == "clicks":
        return clicks
    if kind == "conversions":
        return b.conversions or 0
    return b.views or 0


def campaign_report(db: Session, campaign: LaunchCampaign) -> LaunchReport:
    committed = list(
        db.scalars(
            select(LaunchBooking)
            .where(
                LaunchBooking.campaign_id == campaign.id,
                LaunchBooking.status.in_(BOOKING_COMMITTED),
            )
            .order_by(LaunchBooking.created_at)
        )
    )
    bookings = [b for b in committed if not b.is_design]
    clicks = launch_tracking.valid_click_counts(db, [b.id for b in bookings])
    kind, label = result_kind(campaign)

    pages: list[PageResult] = []
    for b in bookings:
        earned = earned_creator_paise(b)
        cost = earned + fee_for(earned, campaign.fee_bps)
        results = _results(kind, clicks.get(b.id, 0), b)
        pages.append(
            PageResult(
                booking_id=b.id,
                page=page_brief(b.influencer),
                wave_name=b.wave.name,
                status=b.status,
                published_at=b.published_at,
                post_url=b.post_url,
                base_paise=b.base_paise,
                bonus_paise=b.bonus_paise,
                earned_paise=earned,
                cost_paise=cost,
                views=b.views,
                reach=b.reach,
                shares=b.shares,
                valid_clicks=clicks.get(b.id, 0),
                conversions=b.conversions,
                results=results,
                cost_per_result_paise=_div_half_up(cost, results) if results and cost else None,
                bonus_status=b.bonus_status,
            )
        )

    delivered = [p for p in pages if p.status in BOOKING_DELIVERED]
    ranked = sorted(
        (p for p in delivered if p.results),
        key=lambda p: (p.cost_per_result_paise or 0, -p.results, p.page.handle),
    )
    best = (
        ranked[:BEST_PAGES]
        or sorted(delivered, key=lambda p: (-(p.views or 0), p.page.handle))[:BEST_PAGES]
    )

    spend = spend_out(db, campaign)
    total_results = sum(p.results for p in pages)
    views = sum(p.views or 0 for p in pages)
    committed_charge = charge_for(spend.committed_creator_paise, campaign.fee_bps)
    by_wave: dict[uuid.UUID, list[PageResult]] = defaultdict(list)
    wave_of = {b.id: b.wave_id for b in bookings}
    for p in pages:
        by_wave[wave_of[p.booking_id]].append(p)
    waves = [
        WaveResult(
            wave_id=w.id,
            name=w.name,
            publish_from=w.publish_from,
            publish_until=w.publish_until,
            pages_booked=len(by_wave[w.id]),
            posts_published=sum(1 for p in by_wave[w.id] if p.published_at),
            views=sum(p.views or 0 for p in by_wave[w.id]),
            valid_clicks=sum(p.valid_clicks for p in by_wave[w.id]),
            conversions=sum(p.conversions or 0 for p in by_wave[w.id]),
        )
        for w in campaign.waves
    ]
    return LaunchReport(
        campaign_id=campaign.id,
        title=campaign.title,
        status=campaign.status,
        result_label=label,
        pages_booked=len(pages),
        posts_published=sum(1 for p in pages if p.published_at),
        posts_pending=sum(1 for p in pages if not p.published_at),
        pages_reporting=sum(1 for b in bookings if b.metrics_submitted_at),
        views=views,
        reach=sum(p.reach or 0 for p in pages),
        shares=sum(p.shares or 0 for p in pages),
        valid_clicks=sum(p.valid_clicks for p in pages),
        conversions=sum(p.conversions or 0 for p in pages),
        results=total_results,
        plan=_plan(campaign),
        spend=spend,
        remaining_budget_paise=max(0, campaign.budget_paise - committed_charge.total_paise),
        cost_per_result_paise=(
            _div_half_up(spend.earned_total_paise, total_results)
            if total_results and spend.earned_total_paise
            else None
        ),
        cost_per_thousand_views_paise=(
            _div_half_up(spend.earned_total_paise * 1000, views)
            if views and spend.earned_total_paise
            else None
        ),
        best_pages=best,
        pages=pages,
        designs=_design_results(db, campaign, [b for b in committed if b.is_design]),
        waves=waves,
        daily=daily_clicks(db, campaign),
        overlap_note=OVERLAP_NOTE,
    )


def _design_results(
    db: Session, campaign: LaunchCampaign, designs: list[LaunchBooking]
) -> list[DesignResult]:
    if not designs:
        return []
    design, draft = aliased(LaunchSubmission), aliased(LaunchSubmission)
    used = dict(
        db.execute(
            select(design.booking_id, func.count(func.distinct(draft.booking_id)))
            .join(draft, draft.design_id == design.id)
            .where(design.booking_id.in_([b.id for b in designs]))
            .group_by(design.booking_id)
        ).all()
    )
    results = []
    for b in designs:
        earned = earned_creator_paise(b)
        results.append(
            DesignResult(
                booking_id=b.id,
                page=page_brief(b.influencer),
                wave_name=b.wave.name,
                status=b.status,
                base_paise=b.base_paise,
                cost_paise=earned + fee_for(earned, campaign.fee_bps),
                used_by=used.get(b.id, 0),
            )
        )
    return results


def daily_clicks(db: Session, campaign: LaunchCampaign) -> list[DailyClicks]:
    """Valid clicks per India-time day from the first wave to today (or the end), zero-filled."""
    if not campaign.waves:
        return []
    first = clock.to_ist(min(w.publish_from for w in campaign.waves)).date()
    last_wave = max(w.publish_until for w in campaign.waves) + timedelta(
        hours=campaign.bonus_window_hours
    )
    last = min(clock.to_ist(last_wave).date(), clock.to_ist(clock.now()).date())
    if last < first:
        return []
    first = max(first, last - timedelta(days=MAX_DAILY_DAYS - 1))
    day = func.date(func.timezone("Asia/Kolkata", LaunchClick.created_at))
    rows = db.execute(
        select(day, func.count())
        .join(LaunchBooking, LaunchBooking.id == LaunchClick.booking_id)
        .where(LaunchBooking.campaign_id == campaign.id, LaunchClick.valid.is_(True))
        .group_by(day)
    ).all()
    found: dict[date, int] = dict(rows)
    return [
        DailyClicks(
            date=(first + timedelta(days=i)).isoformat(),
            valid_clicks=found.get(first + timedelta(days=i), 0),
        )
        for i in range((last - first).days + 1)
    ]


# ---- the NextBanyan team's queue -----------------------------------------------------------------


def _item(b: LaunchBooking, **extra: Any) -> QueueItem:
    return QueueItem(
        booking_id=b.id,
        campaign_id=b.campaign_id,
        campaign_title=b.campaign.title,
        business_name=b.campaign.business.name,
        handle=b.influencer.handle,
        wave_name=b.wave.name,
        status=b.status,
        is_design=b.is_design,
        **extra,
    )


def admin_queue(db: Session) -> LaunchQueue:
    def bookings(*where: Any, order: Any = LaunchBooking.updated_at) -> list[LaunchBooking]:
        return list(db.scalars(select(LaunchBooking).where(*where).order_by(order)))

    drafts = bookings(LaunchBooking.status == BookingStatus.submitted)
    drafts.sort(key=lambda b: (not b.campaign.is_managed, b.updated_at))
    posts = bookings(
        LaunchBooking.status == BookingStatus.published, order=LaunchBooking.published_at
    )
    metrics = bookings(
        LaunchBooking.metrics_submitted_at.is_not(None),
        LaunchBooking.metrics_confirmed_at.is_(None),
        order=LaunchBooking.metrics_submitted_at,
    )
    held = bookings(LaunchBooking.bonus_status == BonusStatus.held)
    disputes = bookings(
        LaunchBooking.disputed_at.is_not(None),
        LaunchBooking.dispute_resolved_at.is_(None),
        order=LaunchBooking.disputed_at,
    )

    delivered = bookings(LaunchBooking.status.in_(BOOKING_DELIVERED))
    paid: dict[uuid.UUID, set[PayoutKind]] = defaultdict(set)
    if delivered:
        for booking_id, kind in db.execute(
            select(LaunchPayout.booking_id, LaunchPayout.kind).where(
                LaunchPayout.booking_id.in_([b.id for b in delivered])
            )
        ):
            paid[booking_id].add(PayoutKind(kind))
    payouts: list[QueueItem] = []
    for b in delivered:
        if PayoutKind.base not in paid[b.id]:
            payouts.append(
                _item(
                    b,
                    due_at=b.payout_due_at,
                    amount_paise=b.base_paise,
                    kind="base",
                    note=b.influencer.payout_upi,
                )
            )
        if b.bonus_status == BonusStatus.earned and PayoutKind.bonus not in paid[b.id]:
            payouts.append(
                _item(
                    b,
                    due_at=b.bonus_due_at,
                    amount_paise=b.bonus_paise,
                    kind="bonus",
                    note=b.influencer.payout_upi,
                )
            )
    payouts.sort(key=lambda q: (q.due_at is None, q.due_at))

    funding: list[FundingItem] = []
    invoices_due: list[InvoiceDueItem] = []
    for c in db.scalars(
        select(LaunchCampaign)
        .where(LaunchCampaign.status != LaunchStatus.draft)
        .order_by(LaunchCampaign.launched_at)
    ):
        spend = spend_out(db, c)
        plan_total = cap_with_tax(db, c)
        closed = c.status in (LaunchStatus.completed, LaunchStatus.cancelled)
        if closed and spend.uninvoiced_paise > 0:
            invoices_due.append(
                InvoiceDueItem(
                    campaign_id=c.id,
                    title=c.title,
                    business_name=c.business.name,
                    amount_paise=spend.uninvoiced_paise,
                )
            )
        needs_money = c.status == LaunchStatus.active and spend.funded_paise < plan_total
        needs_refund = closed and spend.balance_paise != 0
        if needs_money or needs_refund:
            funding.append(
                FundingItem(
                    campaign_id=c.id,
                    title=c.title,
                    business_name=c.business.name,
                    status=c.status,
                    plan_total_paise=plan_total,
                    owed_paise=spend.earned_total_paise + spend.tax_paise,
                    funded_paise=spend.funded_paise,
                )
            )

    return LaunchQueue(
        drafts_to_review=[
            _item(
                b,
                due_at=b.updated_at,
                note="NextBanyan reviews (managed)" if b.campaign.is_managed else "Brand reviews",
            )
            for b in drafts
        ],
        posts_to_verify=[_item(b, due_at=b.published_at, note=b.post_url) for b in posts],
        metrics_to_confirm=[_item(b, due_at=b.metrics_submitted_at) for b in metrics],
        bonuses_to_decide=[
            _item(b, amount_paise=b.bonus_paise, note=", ".join(b.flag_reasons)) for b in held
        ],
        payouts_due=payouts,
        disputes=[_item(b, due_at=b.disputed_at, note=b.dispute_reason) for b in disputes],
        funding=funding,
        invoices_due=invoices_due,
    )


def queue_size(db: Session) -> int:
    q = admin_queue(db)
    return (
        len(q.posts_to_verify)
        + len(q.metrics_to_confirm)
        + len(q.bonuses_to_decide)
        + len(q.payouts_due)
        + len(q.disputes)
        + len(q.invoices_due)
        + sum(1 for d in q.drafts_to_review if d.note and d.note.startswith("NextBanyan"))
    )


# ---- page earnings ---------------------------------------------------------------------------


def page_earnings(db: Session, page_id: uuid.UUID) -> LaunchEarnings:
    bookings = list(
        db.scalars(
            select(LaunchBooking)
            .join(LaunchWave, LaunchWave.id == LaunchBooking.wave_id)
            .where(
                LaunchBooking.influencer_id == page_id,
                LaunchBooking.status.in_(BOOKING_COMMITTED),
            )
            .order_by(LaunchWave.publish_from.desc())
        )
    )
    paid: dict[uuid.UUID, int] = defaultdict(int)
    if bookings:
        for booking_id, amount in db.execute(
            select(LaunchPayout.booking_id, LaunchPayout.amount_paise).where(
                LaunchPayout.booking_id.in_([b.id for b in bookings])
            )
        ):
            paid[booking_id] += amount
    rows: list[LaunchEarningsRow] = []
    for b in bookings:
        earned = earned_creator_paise(b)
        upcoming = 0
        if b.status not in BOOKING_DELIVERED:
            upcoming = b.base_paise + b.bonus_paise
        elif b.bonus_status in (BonusStatus.pending, BonusStatus.held):
            upcoming = b.bonus_paise
        rows.append(
            LaunchEarningsRow(
                booking_id=b.id,
                is_design=b.is_design,
                campaign_title=b.campaign.title,
                business_name=b.campaign.business.name,
                wave_name=b.wave.name,
                status=b.status,
                base_paise=b.base_paise,
                bonus_paise=b.bonus_paise,
                bonus_status=b.bonus_status,
                earned_paise=earned,
                paid_paise=paid[b.id],
                upcoming_paise=upcoming,
                due_at=b.payout_due_at if paid[b.id] < earned else None,
            )
        )
    earned_total = sum(r.earned_paise for r in rows)
    paid_total = sum(r.paid_paise for r in rows)
    return LaunchEarnings(
        earned_paise=earned_total,
        paid_paise=paid_total,
        owed_paise=max(0, earned_total - paid_total),
        upcoming_paise=sum(r.upcoming_paise for r in rows),
        delivered_posts=sum(1 for b in bookings if b.status in BOOKING_DELIVERED),
        rows=rows,
    )
