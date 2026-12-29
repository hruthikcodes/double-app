"""Numbers for dashboards (BRIEF §7.8). Only verified redemptions count toward money."""

import uuid
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core import clock
from app.models import (
    Branch,
    Business,
    Campaign,
    City,
    Deal,
    InfluencerPayout,
    InfluencerProfile,
    Invoice,
    LaunchCampaign,
    Lead,
    Locality,
    OfferCode,
    Redemption,
)
from app.models.enums import (
    BusinessStatus,
    CampaignStatus,
    DealStatus,
    InvoiceStatus,
    LaunchStatus,
    LeadStatus,
    RedemptionStatus,
    VerificationStatus,
)
from app.schemas.report import (
    AdminOverview,
    BusinessBalance,
    BusinessReport,
    CampaignRow,
    DailyPoint,
    InfluencerDealRow,
    InfluencerReport,
    InfluencerRow,
    Metrics,
    PublicInfluencer,
    PublicRecord,
)
from app.services.deals import offer_url
from app.services.launch_bookings import public_record as launch_public_record
from app.services.launch_reports import queue_size as launch_queue_size

V = RedemptionStatus.verified
LIVE = (RedemptionStatus.pending, RedemptionStatus.flagged, RedemptionStatus.verified)
OPEN = (RedemptionStatus.pending, RedemptionStatus.flagged)
WORTH_MIN_BILLS = 3
DAILY_DAYS = 30


@dataclass
class Acc:
    """Additive counters; derived ratios are computed once at the end."""

    codes_issued: int = 0
    redemptions: int = 0
    pending: int = 0
    verified_bills: int = 0
    refunded: int = 0
    sales_paise: int = 0
    commission_paise: int = 0
    double_fee_paise: int = 0

    def add(self, other: "Acc") -> None:
        for name in (
            "codes_issued",
            "redemptions",
            "pending",
            "verified_bills",
            "refunded",
            "sales_paise",
            "commission_paise",
            "double_fee_paise",
        ):
            setattr(self, name, getattr(self, name) + getattr(other, name))

    def metrics(self) -> Metrics:
        bills, codes = self.verified_bills, self.codes_issued
        cost = self.commission_paise + self.double_fee_paise
        return Metrics(
            codes_issued=codes,
            redemptions=self.redemptions,
            pending=self.pending,
            verified_bills=bills,
            refunded=self.refunded,
            sales_paise=self.sales_paise,
            commission_paise=self.commission_paise,
            double_fee_paise=self.double_fee_paise,
            cost_per_bill_paise=(cost + bills // 2) // bills if bills else None,
            conversion_bps=(bills * 10000 + codes // 2) // codes if codes else None,
        )


def deal_metrics(db: Session, deal_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, Acc]:
    ids = list(deal_ids)
    out: dict[uuid.UUID, Acc] = {i: Acc() for i in ids}
    if not ids:
        return out
    for deal_id, n in db.execute(
        select(OfferCode.deal_id, func.count())
        .where(OfferCode.deal_id.in_(ids))
        .group_by(OfferCode.deal_id)
    ):
        out[deal_id].codes_issued = n
    st = Redemption.status
    rows = db.execute(
        select(
            Redemption.deal_id,
            func.count().filter(st.in_(LIVE)),
            func.count().filter(st.in_(OPEN)),
            func.count().filter(st == V),
            func.count().filter(st == RedemptionStatus.refunded),
            func.coalesce(func.sum(Redemption.bill_amount_paise).filter(st == V), 0),
            func.coalesce(func.sum(Redemption.commission_paise).filter(st == V), 0),
            func.coalesce(func.sum(Redemption.double_fee_paise).filter(st == V), 0),
        )
        .where(Redemption.deal_id.in_(ids))
        .group_by(Redemption.deal_id)
    )
    for deal_id, live, open_, verified, refunded, sales, commission, fee in rows:
        acc = out[deal_id]
        acc.redemptions, acc.pending, acc.verified_bills, acc.refunded = (
            live,
            open_,
            verified,
            refunded,
        )
        acc.sales_paise, acc.commission_paise, acc.double_fee_paise = (
            int(sales),
            int(commission),
            int(fee),
        )
    return out


def daily_series(db: Session, stmt_filter: Select, days: int = DAILY_DAYS) -> list[DailyPoint]:
    """Verified bills per India-time day (by sale date) for the last `days` days, zero-filled."""
    today = clock.to_ist(clock.now()).date()
    first = today - timedelta(days=days - 1)
    start_utc = clock.ist_today_bounds(clock.now() - timedelta(days=days - 1))[0]
    day = func.date(func.timezone("Asia/Kolkata", Redemption.created_at))
    rows = db.execute(
        stmt_filter.with_only_columns(
            day, func.count(), func.coalesce(func.sum(Redemption.bill_amount_paise), 0)
        )
        .where(Redemption.status == V, Redemption.created_at >= start_utc)
        .group_by(day)
    ).all()
    found = {d: (n, int(s)) for d, n, s in rows}
    return [
        DailyPoint(
            date=first + timedelta(days=i),
            verified_bills=found.get(first + timedelta(days=i), (0, 0))[0],
            sales_paise=found.get(first + timedelta(days=i), (0, 0))[1],
        )
        for i in range(days)
    ]


def mark_worth_booking_again(rows: list[InfluencerRow]) -> None:
    """Lowest cost per verified bill among influencers with enough bills: the top third (≥ 1)."""
    qualifying = [
        r
        for r in rows
        if r.metrics.verified_bills >= WORTH_MIN_BILLS and r.metrics.cost_per_bill_paise is not None
    ]
    qualifying.sort(key=lambda r: (r.metrics.cost_per_bill_paise, -r.metrics.verified_bills))
    for r in qualifying[: max(1, len(qualifying) // 3)]:
        r.worth_booking_again = True


def business_report(
    db: Session, business: Business, campaign: Campaign | None = None
) -> BusinessReport:
    campaign_stmt = select(Campaign).where(Campaign.business_id == business.id)
    if campaign is not None:
        campaign_stmt = campaign_stmt.where(Campaign.id == campaign.id)
    campaigns = list(db.scalars(campaign_stmt.order_by(Campaign.created_at.desc())))
    deals = list(db.scalars(select(Deal).where(Deal.campaign_id.in_([c.id for c in campaigns]))))
    per_deal = deal_metrics(db, [d.id for d in deals])

    by_campaign: dict[uuid.UUID, Acc] = defaultdict(Acc)
    by_influencer: dict[uuid.UUID, Acc] = defaultdict(Acc)
    total = Acc()
    for d in deals:
        acc = per_deal[d.id]
        by_campaign[d.campaign_id].add(acc)
        by_influencer[d.influencer_id].add(acc)
        total.add(acc)

    profiles = {d.influencer_id: d.influencer for d in deals}
    booked = {d.influencer_id for d in deals if d.status in (DealStatus.accepted, DealStatus.ended)}
    influencer_rows = [
        InfluencerRow(
            influencer_id=iid,
            handle=profiles[iid].handle,
            display_name=profiles[iid].display_name,
            metrics=acc.metrics(),
        )
        for iid, acc in by_influencer.items()
        if iid in booked or acc.codes_issued or acc.redemptions or acc.refunded
    ]
    mark_worth_booking_again(influencer_rows)
    influencer_rows.sort(key=lambda r: (-r.metrics.verified_bills, r.handle))

    now = clock.now()
    filt = select(Redemption).where(Redemption.campaign_id.in_([c.id for c in campaigns]))
    return BusinessReport(
        business_id=business.id,
        business_name=business.name,
        campaign_id=campaign.id if campaign else None,
        active_campaigns=sum(
            1 for c in campaigns if c.status == CampaignStatus.active and c.ends_at > now
        ),
        totals=total.metrics(),
        campaigns=[
            CampaignRow(
                campaign_id=c.id,
                title=c.title,
                status=c.status,
                is_managed=c.is_managed,
                metrics=by_campaign[c.id].metrics(),
            )
            for c in campaigns
        ],
        influencers=influencer_rows,
        daily=daily_series(db, filt),
    )


def payout_sums(
    db: Session, *, business_id: uuid.UUID | None = None, influencer_id: uuid.UUID | None = None
) -> dict[tuple[uuid.UUID, uuid.UUID], tuple[int, int]]:
    """(business, influencer) → (paid, confirmed)."""
    stmt = select(
        InfluencerPayout.business_id,
        InfluencerPayout.influencer_id,
        func.coalesce(func.sum(InfluencerPayout.amount_paise), 0),
        func.coalesce(
            func.sum(InfluencerPayout.amount_paise).filter(
                InfluencerPayout.influencer_confirmed_at.is_not(None)
            ),
            0,
        ),
    ).group_by(InfluencerPayout.business_id, InfluencerPayout.influencer_id)
    if business_id is not None:
        stmt = stmt.where(InfluencerPayout.business_id == business_id)
    if influencer_id is not None:
        stmt = stmt.where(InfluencerPayout.influencer_id == influencer_id)
    return {(b, i): (int(p), int(c)) for b, i, p, c in db.execute(stmt)}


def earned_commission(
    db: Session, *, business_id: uuid.UUID | None = None, influencer_id: uuid.UUID | None = None
) -> dict[tuple[uuid.UUID, uuid.UUID], int]:
    """(business, influencer) → verified commission (all time)."""
    stmt = (
        select(
            Campaign.business_id,
            Deal.influencer_id,
            func.coalesce(func.sum(Redemption.commission_paise), 0),
        )
        .join(Deal, Deal.id == Redemption.deal_id)
        .join(Campaign, Campaign.id == Redemption.campaign_id)
        .where(Redemption.status == V)
        .group_by(Campaign.business_id, Deal.influencer_id)
    )
    if business_id is not None:
        stmt = stmt.where(Campaign.business_id == business_id)
    if influencer_id is not None:
        stmt = stmt.where(Deal.influencer_id == influencer_id)
    return {(b, i): int(total) for b, i, total in db.execute(stmt)}


def influencer_report(db: Session, profile: InfluencerProfile) -> InfluencerReport:
    deals = list(
        db.scalars(
            select(Deal).where(Deal.influencer_id == profile.id).order_by(Deal.updated_at.desc())
        )
    )
    per_deal = deal_metrics(db, [d.id for d in deals])
    total = Acc()
    by_status: dict[str, int] = defaultdict(int)
    rows: list[InfluencerDealRow] = []
    for d in deals:
        by_status[d.status.value] += 1
        total.add(per_deal[d.id])
        rows.append(
            InfluencerDealRow(
                deal_id=d.id,
                campaign_id=d.campaign_id,
                campaign_title=d.campaign.title,
                business_id=d.campaign.business_id,
                business_name=d.campaign.business.name,
                status=d.status,
                commission_bps=d.commission_bps,
                offer_url=offer_url(d),
                metrics=per_deal[d.id].metrics(),
            )
        )
    earned = earned_commission(db, influencer_id=profile.id)
    payouts = payout_sums(db, influencer_id=profile.id)
    business_ids = {b for b, _ in earned} | {b for b, _ in payouts}
    names = dict(
        db.execute(select(Business.id, Business.name).where(Business.id.in_(business_ids))).all()
    )
    balances = []
    for bid in sorted(business_ids, key=lambda b: names.get(b, "")):
        e = earned.get((bid, profile.id), 0)
        paid, confirmed = payouts.get((bid, profile.id), (0, 0))
        balances.append(
            BusinessBalance(
                business_id=bid,
                business_name=names.get(bid, "?"),
                earned_paise=e,
                paid_paise=paid,
                confirmed_paise=confirmed,
                outstanding_paise=e - paid,
            )
        )
    unconfirmed = db.scalar(
        select(func.count())
        .select_from(InfluencerPayout)
        .where(
            InfluencerPayout.influencer_id == profile.id,
            InfluencerPayout.influencer_confirmed_at.is_(None),
        )
    )
    earned_total = sum(b.earned_paise for b in balances)
    paid_total = sum(b.paid_paise for b in balances)
    return InfluencerReport(
        influencer_id=profile.id,
        handle=profile.handle,
        totals=total.metrics(),
        deals_by_status=dict(by_status),
        deals=rows,
        businesses=balances,
        earned_paise=earned_total,
        paid_paise=paid_total,
        outstanding_paise=earned_total - paid_total,
        unconfirmed_payouts=unconfirmed or 0,
    )


def admin_overview(db: Session) -> AdminOverview:
    now = clock.now()
    month = clock.period_of(now)
    month_start, month_end = clock.period_bounds(month)

    def count(stmt: Select) -> int:
        return int(db.scalar(stmt) or 0)

    verified_bills, gmv = db.execute(
        select(func.count(), func.coalesce(func.sum(Redemption.bill_amount_paise), 0)).where(
            Redemption.status == V
        )
    ).one()
    revenue = db.scalar(
        select(func.coalesce(func.sum(Redemption.double_fee_paise), 0)).where(
            Redemption.status == V,
            Redemption.verified_at >= month_start,
            Redemption.verified_at < month_end,
        )
    )
    return AdminOverview(
        businesses=count(select(func.count()).select_from(Business)),
        active_businesses=count(
            select(func.count())
            .select_from(Business)
            .where(Business.status == BusinessStatus.active)
        ),
        influencers=count(select(func.count()).select_from(InfluencerProfile)),
        verified_influencers=count(
            select(func.count())
            .select_from(InfluencerProfile)
            .where(InfluencerProfile.verification_status == VerificationStatus.verified)
        ),
        active_campaigns=count(
            select(func.count())
            .select_from(Campaign)
            .where(Campaign.status == CampaignStatus.active, Campaign.ends_at > now)
        ),
        verified_bills=verified_bills,
        gmv_paise=int(gmv),
        double_revenue_month_paise=int(revenue or 0),
        month=month,
        influencers_waiting=count(
            select(func.count())
            .select_from(InfluencerProfile)
            .where(
                InfluencerProfile.verification_status == VerificationStatus.pending,
                InfluencerProfile.submitted_at.is_not(None),
            )
        ),
        flagged_redemptions=count(
            select(func.count())
            .select_from(Redemption)
            .where(Redemption.status == RedemptionStatus.flagged)
        ),
        new_leads=count(
            select(func.count()).select_from(Lead).where(Lead.status == LeadStatus.new)
        ),
        draft_invoices=count(
            select(func.count()).select_from(Invoice).where(Invoice.status == InvoiceStatus.draft)
        ),
        active_launch_campaigns=count(
            select(func.count())
            .select_from(LaunchCampaign)
            .where(LaunchCampaign.status == LaunchStatus.active)
        ),
        launch_actions=launch_queue_size(db),
    )


def public_profile(db: Session, profile: InfluencerProfile) -> PublicInfluencer:
    """The public 'verified sales record'. Counts only, never earnings."""
    now = clock.now()
    worked = list(
        db.execute(
            select(Campaign.id, Campaign.business_id, Campaign.status, Campaign.ends_at)
            .join(Deal, Deal.campaign_id == Campaign.id)
            .where(
                Deal.influencer_id == profile.id,
                Deal.status.in_([DealStatus.accepted, DealStatus.ended]),
            )
            .distinct()
        )
    )
    completed = {
        cid for cid, _, status, ends in worked if status == CampaignStatus.completed or ends <= now
    }
    bills = db.scalar(
        select(func.count())
        .select_from(Redemption)
        .join(Deal, Deal.id == Redemption.deal_id)
        .where(Deal.influencer_id == profile.id, Redemption.status == V)
    )
    areas = db.scalars(
        select(Locality.name)
        .join(Branch, Branch.locality_id == Locality.id)
        .join(Redemption, Redemption.branch_id == Branch.id)
        .join(Deal, Deal.id == Redemption.deal_id)
        .where(Deal.influencer_id == profile.id, Redemption.status == V)
        .distinct()
        .order_by(Locality.name)
    ).all()
    city = db.get(City, profile.home_city_id) if profile.home_city_id else None
    return PublicInfluencer(
        handle=profile.handle,
        display_name=profile.display_name,
        avatar_url=profile.avatar_url,
        platform=profile.platform.value,
        account_type=profile.account_type.value,
        languages=list(profile.languages),
        profile_url=profile.profile_url,
        niches=list(profile.niches),
        follower_count=profile.follower_count,
        bio=profile.bio,
        home_city=city.name if city else None,
        verified=profile.verification_status == VerificationStatus.verified,
        id=profile.id,
        portfolio=[i.id for i in profile.portfolio] if profile.is_designer else [],
        record=PublicRecord(
            campaigns_completed=len(completed),
            verified_bills=bills or 0,
            areas_reached=list(areas),
            businesses_worked_with=len({bid for _, bid, _, _ in worked}),
            launch_posts_delivered=launch_public_record(db, profile.id),
        ),
    )
