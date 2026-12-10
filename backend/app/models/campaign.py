import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    Text,
    false,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, IdMixin, TimestampMixin, str_enum
from app.models.business import Business
from app.models.enums import CampaignStatus, DealEventType, DealStatus
from app.models.influencer import InfluencerProfile


class Campaign(IdMixin, TimestampMixin, Base):
    __tablename__ = "campaigns"
    __table_args__ = (
        CheckConstraint(
            "default_commission_bps >= 0 AND default_commission_bps <= 10000",
            name="commission_range",
        ),
        CheckConstraint("budget_paise >= 0", name="budget_nonneg"),
        CheckConstraint("ends_at > starts_at", name="dates_order"),
    )

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    is_managed: Mapped[bool] = mapped_column(default=False, server_default=false())
    title: Mapped[str] = mapped_column(String(140))
    offer_text: Mapped[str] = mapped_column(String(200))
    terms: Mapped[str | None] = mapped_column(Text)
    target_city_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cities.id"))
    target_locality_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(PGUUID(as_uuid=True)), default=list, server_default=text("'{}'")
    )
    target_age_brackets: Mapped[list[str]] = mapped_column(
        ARRAY(String(8)), default=list, server_default=text("'{}'")
    )
    niches: Mapped[list[str]] = mapped_column(
        ARRAY(String(20)), default=list, server_default=text("'{}'")
    )
    default_commission_bps: Mapped[int]
    budget_paise: Mapped[int] = mapped_column(BigInteger)
    min_bill_paise: Mapped[int | None] = mapped_column(BigInteger)
    max_redemptions: Mapped[int | None]
    code_expiry_hours: Mapped[int] = mapped_column(default=72)
    require_phone: Mapped[bool] = mapped_column(default=False, server_default=false())
    refund_window_days: Mapped[int] = mapped_column(default=3)
    double_fee_per_bill_paise: Mapped[int] = mapped_column(BigInteger, default=3000)
    double_fee_cap_paise: Mapped[int | None] = mapped_column(BigInteger, default=150000)
    starts_at: Mapped[datetime]
    ends_at: Mapped[datetime]
    status: Mapped[CampaignStatus] = mapped_column(
        str_enum(CampaignStatus, "campaign_status"), default=CampaignStatus.draft, index=True
    )
    branch_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(PGUUID(as_uuid=True)), default=list, server_default=text("'{}'")
    )

    business: Mapped[Business] = relationship(lazy="joined")


ACTIVE_DEAL_STATUSES = ("proposed", "countered", "accepted")


class Deal(IdMixin, TimestampMixin, Base):
    __tablename__ = "deals"
    __table_args__ = (
        Index(
            "uq_deals_campaign_influencer_open",
            "campaign_id",
            "influencer_id",
            unique=True,
            postgresql_where=text("status IN ('proposed', 'countered', 'accepted')"),
        ),
        CheckConstraint("commission_bps >= 0 AND commission_bps <= 10000", name="commission_range"),
    )

    campaign_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("campaigns.id", ondelete="CASCADE"), index=True
    )
    influencer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("influencer_profiles.id"), index=True
    )
    status: Mapped[DealStatus] = mapped_column(
        str_enum(DealStatus, "deal_status"), default=DealStatus.proposed, index=True
    )
    commission_bps: Mapped[int]
    budget_paise: Mapped[int | None] = mapped_column(BigInteger)
    message: Mapped[str | None] = mapped_column(Text)
    slug: Mapped[str | None] = mapped_column(String(80), unique=True)
    accepted_at: Mapped[datetime | None]
    ended_at: Mapped[datetime | None]

    campaign: Mapped[Campaign] = relationship(lazy="joined")
    influencer: Mapped[InfluencerProfile] = relationship(lazy="joined")


class DealEvent(IdMixin, TimestampMixin, Base):
    __tablename__ = "deal_events"

    deal_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("deals.id", ondelete="CASCADE"), index=True
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    type: Mapped[DealEventType] = mapped_column(str_enum(DealEventType, "deal_event_type"))
    payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'")
    )
