"""How NextBanyan is doing, and how much each feature is used, for the team.

A period is a number of days up to today (in India), compared with as many days before it.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Literal

from sqlalchemy import ColumnElement, Select, and_, case, func, or_, select
from sqlalchemy.orm import Session

from app.core import clock
from app.models import (
    AuditLog,
    Business,
    Campaign,
    Deal,
    InfluencerProfile,
    Invoice,
    LaunchBooking,
    LaunchCampaign,
    LaunchClick,
    LaunchLedgerEntry,
    Lead,
    OfferCode,
    Redemption,
    User,
)
from app.models.enums import (
    BusinessStatus,
    CampaignStatus,
    InvoiceStatus,
    LaunchStatus,
    LeadStatus,
    LedgerKind,
    RedemptionStatus,
    Role,
    VerificationStatus,
)
from app.schemas.insights import FeatureUse, Figure, Insights, TopRow, Unit
from app.schemas.report import AdminOverview
from app.services import money, system
from app.services.launch_reports import queue_size as launch_queue_size

Bucket = Literal["day", "week", "month"]
V = Redemption.status == RedemptionStatus.verified
TOP = 5


@dataclass(frozen=True)
class Metric:
    key: str
    label: str
    group: Literal["people", "local", "launch"]
    at: Any  # the time it happened
    where: tuple[ColumnElement[bool], ...] = ()
    value: Any = None  # counts rows when it's left out
    unit: Unit = "count"


NOT_TEAM = User.role != Role.admin
METRICS = (
    Metric("signups", "New accounts", "people", User.created_at, (NOT_TEAM,)),
    Metric(
        "active",
        "People who did something",
        "people",
        AuditLog.created_at,
        (AuditLog.actor_user_id.in_(select(User.id).where(NOT_TEAM)),),
        func.count(AuditLog.actor_user_id.distinct()),
    ),
    Metric("enquiries", "Enquiries", "people", Lead.created_at),
    Metric("deals", "Deals accepted", "local", Deal.accepted_at),
    Metric("codes", "Codes given out", "local", OfferCode.issued_at),
    Metric("bills", "Bills verified", "local", Redemption.verified_at, (V,)),
    Metric(
        "sales",
        "Sales through creators",
        "local",
        Redemption.verified_at,
        (V,),
        func.sum(Redemption.bill_amount_paise),
        "money",
    ),
    Metric(
        "fees",
        "Our fees on bills",
        "local",
        Redemption.verified_at,
        (V,),
        func.sum(Redemption.double_fee_paise),
        "money",
    ),
    Metric("offers", "Offers sent to pages", "launch", LaunchBooking.created_at),
    Metric("posts", "Posts and designs delivered", "launch", LaunchBooking.published_at),
    Metric(
        "clicks", "Clicks on tracking links", "launch", LaunchClick.created_at, (LaunchClick.valid,)
    ),
    Metric(
        "received",
        "Money from brands",
        "launch",
        LaunchLedgerEntry.received_at,
        (LaunchLedgerEntry.kind == LedgerKind.funding,),
        func.sum(LaunchLedgerEntry.amount_paise),
        "money",
    ),
)

# What counts as using a feature: the recorded actions, or the start of them.
FEATURES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("signup", "Signing up", ("user.signed_up",)),
    ("login", "Logging in", ("user.logged_in",)),
    ("profile", "Creator pages and audience", (
        "influencer.created", "influencer.updated", "influencer.audience_updated",
        "influencer.insights_uploaded", "influencer.portfolio_",
    )),
    ("checks", "Checking creators", (
        "influencer.verified", "influencer.rejected", "influencer.ownership_verified",
    )),
    ("instagram", "Connecting Instagram", ("instagram.connected",)),
    ("business", "Business details and branches", ("business.", "branch.")),
    ("staff", "Counter staff", ("staff.",)),
    ("campaigns", "Local campaigns", ("campaign.",)),
    ("deals", "Invitations and deals", ("deal.",)),
    ("bills", "Entering bills", ("redemption.created",)),
    ("refunds", "Refunds and bill checks", (
        "redemption.refunded", "redemption.approved", "redemption.rejected",
        "redemption.corrected", "redemption.cancelled", "code.",
    )),
    ("payouts", "Payments to creators", ("payout.",)),
    ("launch", "Launch Campaigns", ("launch.",)),
    ("groups", "Saved page groups", ("page_group.",)),
    ("offers", "Offers to pages", (
        "launch_booking.offered", "launch_booking.accepted", "launch_booking.declined",
        "launch_booking.withdrawn",
    )),
    ("drafts", "Drafts and designs", ("launch_booking.draft_",)),
    ("posts", "Posts and their numbers", (
        "launch_booking.published", "launch_booking.delivery_verified", "launch_booking.metrics_",
        "launch_booking.conversions_recorded",
    )),
    ("page_payments", "Payments to pages", (
        "launch_booking.base_paid", "launch_booking.bonus_paid", "launch_booking.payment_confirmed",
    )),
    ("problems", "Reported problems", ("launch_booking.dispute_",)),
    ("invoices", "Invoices", ("invoice.",)),
    ("online", "Online payments", ("payment.",)),
    ("updates", "Email and WhatsApp updates", ("updates.",)),
    ("enquiries", "Enquiries from the website", ("lead.received",)),
)  # fmt: skip


# ---- right now -------------------------------------------------------------------------------


def admin_overview(db: Session) -> AdminOverview:
    now = clock.now()
    month = clock.period_of(now)
    month_start, month_end = clock.period_bounds(month)

    def count(stmt: Select) -> int:
        return int(db.scalar(stmt) or 0)

    verified_bills, gmv = db.execute(
        select(func.count(), func.coalesce(func.sum(Redemption.bill_amount_paise), 0)).where(V)
    ).one()
    revenue = db.scalar(
        select(func.coalesce(func.sum(Redemption.double_fee_paise), 0)).where(
            V,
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
        refunds_due=money.refunds_due(db),
        problems=system.problems(db),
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


# ---- over time -------------------------------------------------------------------------------


def _bucket_of(days: int) -> Bucket:
    return "day" if days <= 31 else "week" if days <= 120 else "month"


def _start_of(day: date, bucket: Bucket) -> date:
    if bucket == "week":
        return day - timedelta(days=day.weekday())
    return day.replace(day=1) if bucket == "month" else day


def _buckets(start: date, end: date, bucket: Bucket) -> list[date]:
    days = (start + timedelta(days=n) for n in range((end - start).days + 1))
    return list(dict.fromkeys(_start_of(day, bucket) for day in days))


@dataclass(frozen=True)
class Period:
    start: date
    end: date  # the last day in it

    def during(self, at: Any) -> ColumnElement[bool]:
        after = clock.ist_midnight(self.end + timedelta(days=1))
        return and_(at >= clock.ist_midnight(self.start), at < after)


def _figure(db: Session, m: Metric, now: Period, before: Period, bucket: Bucket) -> Figure:
    value = m.value if m.value is not None else func.count()

    def total(period: Period) -> int:
        return int(db.scalar(select(value).where(period.during(m.at), *m.where)) or 0)

    day = func.date(func.date_trunc(bucket, func.timezone(clock.IST.key, m.at)))
    found = dict(
        db.execute(select(day, value).where(now.during(m.at), *m.where).group_by(day)).all()
    )
    return Figure(
        key=m.key,
        label=m.label,
        group=m.group,
        unit=m.unit,
        now=total(now),
        before=total(before),
        series=[int(found.get(d) or 0) for d in _buckets(now.start, now.end, bucket)],
    )


def _is(prefix: str) -> ColumnElement[bool]:
    if prefix.endswith((".", "_")):
        return AuditLog.action.startswith(prefix, autoescape=True)
    return AuditLog.action == prefix


def _features(db: Session, now: Period, before: Period) -> list[FeatureUse]:
    feature = case(
        *((or_(*map(_is, prefixes)), key) for key, _, prefixes in FEATURES), else_=None
    ).label("feature")
    at = AuditLog.created_at
    in_now = now.during(at)
    rows = db.execute(
        select(
            feature,
            func.count().filter(in_now),
            func.count().filter(before.during(at)),
            func.count(AuditLog.actor_user_id.distinct()).filter(in_now),
            func.max(at),
        ).group_by(feature)
    ).all()
    found = {key: numbers for key, *numbers in rows}
    out = []
    for key, label, _ in FEATURES:
        used, earlier, people, last = found.get(key, (0, 0, 0, None))
        out.append(
            FeatureUse(
                key=key, label=label, now=used, before=earlier, people=people, last_used_at=last
            )
        )
    return out


def _codes_given_out(db: Session, now: Period, before: Period) -> FeatureUse:
    """Customers don't have accounts, so this one isn't in the activity log."""
    at = OfferCode.issued_at
    used, earlier, last = db.execute(
        select(
            func.count().filter(now.during(at)),
            func.count().filter(before.during(at)),
            func.max(at),
        )
    ).one()
    return FeatureUse(
        key="codes",
        label="Codes for customers",
        now=used,
        before=earlier,
        people=used,  # one code is for one customer
        last_used_at=last,
    )


def _top(rows: Sequence[Any], prefix: str = "") -> list[TopRow]:
    return [
        TopRow(id=i, name=f"{prefix}{name}", count=n, paise=paise) for i, name, n, paise in rows
    ]


def build(db: Session, days: int) -> Insights:
    today = clock.to_ist(clock.now()).date()
    now = Period(today - timedelta(days=days - 1), today)
    before = Period(now.start - timedelta(days=days), now.start - timedelta(days=1))
    bucket = _bucket_of(days)

    sales = func.sum(Redemption.bill_amount_paise)
    billed = (V, now.during(Redemption.verified_at))
    businesses = db.execute(
        select(Business.id, Business.name, func.count(), sales)
        .join(Campaign, Campaign.business_id == Business.id)
        .join(Redemption, Redemption.campaign_id == Campaign.id)
        .where(*billed)
        .group_by(Business.id, Business.name)
        .order_by(sales.desc(), Business.name)
        .limit(TOP)
    ).all()
    creators = db.execute(
        select(InfluencerProfile.id, InfluencerProfile.handle, func.count(), sales)
        .join(Deal, Deal.influencer_id == InfluencerProfile.id)
        .join(Redemption, Redemption.deal_id == Deal.id)
        .where(*billed)
        .group_by(InfluencerProfile.id, InfluencerProfile.handle)
        .order_by(sales.desc(), InfluencerProfile.handle)
        .limit(TOP)
    ).all()
    clicks = func.count(LaunchClick.id)
    pages = db.execute(
        select(InfluencerProfile.id, InfluencerProfile.handle, clicks, None)
        .join(LaunchBooking, LaunchBooking.influencer_id == InfluencerProfile.id)
        .join(LaunchClick, LaunchClick.booking_id == LaunchBooking.id)
        .where(LaunchClick.valid, now.during(LaunchClick.created_at))
        .group_by(InfluencerProfile.id, InfluencerProfile.handle)
        .order_by(clicks.desc(), InfluencerProfile.handle)
        .limit(TOP)
    ).all()
    features = [*_features(db, now, before), _codes_given_out(db, now, before)]
    features.sort(key=lambda f: (-f.now, f.label))
    return Insights(
        start=now.start,
        end=now.end,
        days=days,
        bucket=bucket,
        buckets=_buckets(now.start, now.end, bucket),
        figures=[_figure(db, m, now, before, bucket) for m in METRICS],
        top_businesses=_top(businesses),
        top_creators=_top(creators, "@"),
        top_pages=_top(pages, "@"),
        features=features,
    )
