"""Launch Campaigns: a brand, PR agency or production house books many pages through one campaign.

campaign ─┬─ waves (publish windows, e.g. "15 days before release")
          ├─ lines (page mix per wave: account type × pages × base fee × bonus;
          │         a line of designers is number of designs × fee per design)
          └─ bookings (one page or designer in one wave)
                  ├─ submissions (drafts for brand approval)
                  ├─ clicks (tracking-link visits)
                  └─ payouts (base and bonus)
Money the brand pays NextBanyan for the campaign, and refunds of unspent budget, go in the ledger.
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, IdMixin, TimestampMixin, str_enum
from app.models.business import Business
from app.models.enums import (
    AccountType,
    BonusMetric,
    BonusStatus,
    BookingStatus,
    ContentRating,
    LaunchIndustry,
    LaunchObjective,
    LaunchStatus,
    LedgerKind,
    PayoutKind,
    SubmissionStatus,
)
from app.models.influencer import InfluencerProfile


class LaunchCampaign(IdMixin, TimestampMixin, Base):
    __tablename__ = "launch_campaigns"
    __table_args__ = (
        CheckConstraint("budget_paise > 0", name="budget_positive"),
        CheckConstraint("fee_bps >= 0 AND fee_bps < 10000", name="fee_range"),
        CheckConstraint(
            "bonus_threshold IS NULL OR bonus_threshold > 0", name="bonus_threshold_positive"
        ),
        CheckConstraint("bonus_window_hours > 0", name="bonus_window_positive"),
        CheckConstraint("offer_expiry_hours > 0", name="offer_expiry_positive"),
    )

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    is_managed: Mapped[bool] = mapped_column(default=False, server_default=false())
    title: Mapped[str] = mapped_column(String(140))
    industry: Mapped[LaunchIndustry] = mapped_column(str_enum(LaunchIndustry, "launch_industry"))
    objective: Mapped[LaunchObjective] = mapped_column(
        str_enum(LaunchObjective, "launch_objective")
    )
    brief: Mapped[str] = mapped_column(Text)  # what to make
    deliverables: Mapped[str] = mapped_column(String(300))
    dos_and_donts: Mapped[str | None] = mapped_column(Text)
    destination_url: Mapped[str | None] = mapped_column(String(500))  # where tracking links go
    target_city_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(PGUUID(as_uuid=True)), default=list, server_default=text("'{}'")
    )
    target_states: Mapped[list[str]] = mapped_column(
        ARRAY(String(80)), default=list, server_default=text("'{}'")
    )
    target_age_brackets: Mapped[list[str]] = mapped_column(
        ARRAY(String(8)), default=list, server_default=text("'{}'")
    )
    languages: Mapped[list[str]] = mapped_column(
        ARRAY(String(16)), default=list, server_default=text("'{}'")
    )
    max_content_rating: Mapped[ContentRating] = mapped_column(
        str_enum(ContentRating, "content_rating"), default=ContentRating.general
    )
    launch_date: Mapped[datetime | None]  # e.g. the release day; wave templates count from it
    budget_paise: Mapped[int] = mapped_column(BigInteger)  # most the brand pays, fee included
    # Copied from platform settings at creation, so later changes never touch this campaign.
    fee_bps: Mapped[int]
    offer_expiry_hours: Mapped[int] = mapped_column(default=24)
    bonus_metric: Mapped[BonusMetric] = mapped_column(
        str_enum(BonusMetric, "bonus_metric"), default=BonusMetric.none
    )
    bonus_threshold: Mapped[int | None]
    bonus_window_hours: Mapped[int] = mapped_column(default=24)
    result_label: Mapped[str | None] = mapped_column(String(60))  # "ticket-link clicks"
    status: Mapped[LaunchStatus] = mapped_column(
        str_enum(LaunchStatus, "launch_status"), default=LaunchStatus.draft, index=True
    )
    # The brand confirmed it may use the promotional assets and makes no misleading claims.
    declarations_accepted_at: Mapped[datetime | None]
    launched_at: Mapped[datetime | None]
    completed_at: Mapped[datetime | None]
    cancelled_at: Mapped[datetime | None]

    business: Mapped[Business] = relationship(lazy="joined")
    waves: Mapped[list["LaunchWave"]] = relationship(
        order_by="LaunchWave.position", cascade="all, delete-orphan", lazy="selectin"
    )
    lines: Mapped[list["LaunchLine"]] = relationship(
        order_by="LaunchLine.created_at", cascade="all, delete-orphan", lazy="selectin"
    )


class LaunchWave(IdMixin, TimestampMixin, Base):
    """A publishing window, e.g. 'Trailer-related content', 7 days before release."""

    __tablename__ = "launch_waves"
    __table_args__ = (
        UniqueConstraint("campaign_id", "position"),
        CheckConstraint("publish_until > publish_from", name="window_order"),
    )

    campaign_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("launch_campaigns.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int]
    name: Mapped[str] = mapped_column(String(80))
    brief: Mapped[str | None] = mapped_column(Text)
    publish_from: Mapped[datetime]
    publish_until: Mapped[datetime]


class LaunchLine(IdMixin, TimestampMixin, Base):
    """Part of the page mix: e.g. 40 meme pages in the release-day wave at ₹3,500 + ₹500 bonus."""

    __tablename__ = "launch_lines"
    __table_args__ = (
        CheckConstraint("pages_needed >= 1", name="pages_positive"),
        CheckConstraint("base_paise > 0", name="base_positive"),
        CheckConstraint("bonus_paise >= 0", name="bonus_nonneg"),
    )

    campaign_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("launch_campaigns.id", ondelete="CASCADE"), index=True
    )
    wave_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("launch_waves.id", ondelete="CASCADE"), index=True
    )
    account_type: Mapped[AccountType] = mapped_column(str_enum(AccountType, "account_type"))
    pages_needed: Mapped[int]
    base_paise: Mapped[int] = mapped_column(BigInteger)
    bonus_paise: Mapped[int] = mapped_column(BigInteger, default=0)

    wave: Mapped[LaunchWave] = relationship(lazy="joined")

    @property
    def is_design(self) -> bool:
        """Designs made for the campaign's pages, rather than posts by pages."""
        return self.account_type == AccountType.designer


class LaunchBooking(IdMixin, TimestampMixin, Base):
    """One page's part in one wave. `created_at` is when the offer was sent.

    Offer terms (`base_paise`, `bonus_paise`) are snapshots, so editing a line never changes an
    offer already made. A page gets at most one booking per wave, so a page that declined is never
    asked again for the same wave.
    """

    __tablename__ = "launch_bookings"
    __table_args__ = (
        UniqueConstraint("wave_id", "influencer_id"),
        Index("ix_launch_bookings_campaign_status", "campaign_id", "status"),
        CheckConstraint("base_paise > 0 AND bonus_paise >= 0", name="terms_valid"),
    )

    campaign_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("launch_campaigns.id", ondelete="CASCADE")
    )
    line_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("launch_lines.id", ondelete="CASCADE"), index=True
    )
    wave_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("launch_waves.id", ondelete="CASCADE"))
    influencer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("influencer_profiles.id"), index=True
    )
    status: Mapped[BookingStatus] = mapped_column(
        str_enum(BookingStatus, "booking_status"), default=BookingStatus.offered, index=True
    )
    base_paise: Mapped[int] = mapped_column(BigInteger)
    bonus_paise: Mapped[int] = mapped_column(BigInteger, default=0)
    source: Mapped[str] = mapped_column(String(16), default="match")  # how the page was picked
    match_score: Mapped[float | None]
    offer_expires_at: Mapped[datetime]
    responded_at: Mapped[datetime | None]
    decline_reason: Mapped[str | None] = mapped_column(Text)
    tracking_code: Mapped[str | None] = mapped_column(String(16), unique=True)
    post_url: Mapped[str | None] = mapped_column(String(500))
    published_at: Mapped[datetime | None]
    reminded_at: Mapped[datetime | None]  # "your window is open" reminder sent
    delivery_verified_at: Mapped[datetime | None]
    payout_due_at: Mapped[datetime | None]  # base fee due: delivery verified + 48 hours
    views: Mapped[int | None]
    reach: Mapped[int | None]
    shares: Mapped[int | None]
    likes: Mapped[int | None]
    insights_path: Mapped[str | None] = mapped_column(String(300))
    metrics_submitted_at: Mapped[datetime | None]
    metrics_confirmed_at: Mapped[datetime | None]
    # Read from the page's connected Instagram account, daily for two weeks.
    metrics_from_instagram: Mapped[bool] = mapped_column(default=False, server_default="false")
    instagram_media_id: Mapped[str | None] = mapped_column(String(32))
    conversions: Mapped[int | None]  # confirmed by the brand
    bonus_status: Mapped[BonusStatus | None] = mapped_column(str_enum(BonusStatus, "bonus_status"))
    bonus_decided_at: Mapped[datetime | None]
    bonus_due_at: Mapped[datetime | None]
    flag_reasons: Mapped[list[str]] = mapped_column(
        ARRAY(String(32)), default=list, server_default=text("'{}'")
    )
    cancel_reason: Mapped[str | None] = mapped_column(Text)
    completed_at: Mapped[datetime | None]
    disputed_at: Mapped[datetime | None]
    dispute_reason: Mapped[str | None] = mapped_column(Text)
    dispute_raised_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    dispute_resolved_at: Mapped[datetime | None]
    dispute_resolution: Mapped[str | None] = mapped_column(Text)
    # The invoice that charges the brand for the base fee / the bonus (each at most once).
    base_invoice_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("invoices.id", ondelete="SET NULL"), index=True
    )
    bonus_invoice_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("invoices.id", ondelete="SET NULL"), index=True
    )

    campaign: Mapped[LaunchCampaign] = relationship(lazy="joined")
    line: Mapped[LaunchLine] = relationship(lazy="joined")
    wave: Mapped[LaunchWave] = relationship(lazy="joined")
    influencer: Mapped[InfluencerProfile] = relationship(lazy="joined")

    @property
    def is_design(self) -> bool:
        return self.line.is_design


class LaunchSubmission(IdMixin, TimestampMixin, Base):
    """A draft the page sends for brand approval before posting."""

    __tablename__ = "launch_submissions"
    __table_args__ = (UniqueConstraint("booking_id", "version"),)

    booking_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("launch_bookings.id", ondelete="CASCADE"), index=True
    )
    version: Mapped[int]
    caption: Mapped[str] = mapped_column(Text)
    media_paths: Mapped[list[str]] = mapped_column(
        ARRAY(String(300)), default=list, server_default=text("'{}'")
    )
    media_link: Mapped[str | None] = mapped_column(String(500))  # e.g. a video draft elsewhere
    # A page's draft that uses a designer's approved design from the same campaign.
    design_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("launch_submissions.id", ondelete="SET NULL"), index=True
    )
    status: Mapped[SubmissionStatus] = mapped_column(
        str_enum(SubmissionStatus, "submission_status"), default=SubmissionStatus.pending
    )
    feedback: Mapped[str | None] = mapped_column(Text)
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    reviewed_at: Mapped[datetime | None]


class LaunchClick(IdMixin, TimestampMixin, Base):
    """A visit to a page's tracking link. Only keyed hashes of the visitor are stored."""

    __tablename__ = "launch_clicks"
    __table_args__ = (Index("ix_launch_clicks_booking_created", "booking_id", "created_at"),)

    booking_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("launch_bookings.id", ondelete="CASCADE")
    )
    valid: Mapped[bool]
    reason: Mapped[str | None] = mapped_column(String(16))  # why it doesn't count
    visitor_hash: Mapped[str | None] = mapped_column(String(64))
    ip_hash: Mapped[str | None] = mapped_column(String(64))
    ua_hash: Mapped[str | None] = mapped_column(String(64))


class LaunchPayout(IdMixin, TimestampMixin, Base):
    """Money NextBanyan paid a page for a booking (recorded by the NextBanyan team)."""

    __tablename__ = "launch_payouts"
    __table_args__ = (
        UniqueConstraint("booking_id", "kind"),
        CheckConstraint("amount_paise > 0", name="amount_positive"),
    )

    booking_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("launch_bookings.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[PayoutKind] = mapped_column(str_enum(PayoutKind, "payout_kind"))
    amount_paise: Mapped[int] = mapped_column(BigInteger)
    reference: Mapped[str] = mapped_column(String(120))
    paid_at: Mapped[datetime]
    recorded_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    confirmed_at: Mapped[datetime | None]  # the page confirmed it arrived
    note: Mapped[str | None] = mapped_column(Text)


class LaunchLedgerEntry(IdMixin, TimestampMixin, Base):
    """Campaign money between the brand and NextBanyan: funding received or refunds issued."""

    __tablename__ = "launch_ledger"
    __table_args__ = (CheckConstraint("amount_paise > 0", name="amount_positive"),)

    campaign_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("launch_campaigns.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[LedgerKind] = mapped_column(str_enum(LedgerKind, "ledger_kind"))
    amount_paise: Mapped[int] = mapped_column(BigInteger)
    reference: Mapped[str] = mapped_column(String(120))
    received_at: Mapped[datetime]
    recorded_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    note: Mapped[str | None] = mapped_column(Text)


class PageGroup(IdMixin, TimestampMixin, Base):
    """Pages a brand saved after a good campaign, to book them again."""

    __tablename__ = "page_groups"
    __table_args__ = (UniqueConstraint("business_id", "name"),)

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(80))
    influencer_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(PGUUID(as_uuid=True)), default=list, server_default=text("'{}'")
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
