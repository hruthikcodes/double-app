import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TimestampMixin, str_enum
from app.models.enums import InvoiceStatus


class InfluencerPayout(IdMixin, TimestampMixin, Base):
    """Money the business paid an influencer directly (NextBanyan only records it)."""

    __tablename__ = "influencer_payouts"
    __table_args__ = (CheckConstraint("amount_paise > 0", name="amount_positive"),)

    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id"), index=True)
    influencer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("influencer_profiles.id"), index=True
    )
    period: Mapped[str] = mapped_column(String(7))  # YYYY-MM (IST)
    amount_paise: Mapped[int] = mapped_column(BigInteger)
    reference: Mapped[str] = mapped_column(String(120))
    paid_at: Mapped[datetime]
    recorded_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    influencer_confirmed_at: Mapped[datetime | None]
    note: Mapped[str | None] = mapped_column(Text)


class Invoice(IdMixin, TimestampMixin, Base):
    """NextBanyan's invoice to a business: per-bill fees (Local Promotions), or the delivered work
    and fee of one Launch Campaign (`launch_campaign_id` set)."""

    __tablename__ = "invoices"

    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id"), index=True)
    campaign_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("campaigns.id"))
    launch_campaign_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("launch_campaigns.id"), index=True
    )
    number: Mapped[str] = mapped_column(String(20), unique=True)
    period: Mapped[str | None] = mapped_column(String(7))
    line_items: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default=text("'[]'"))
    subtotal_paise: Mapped[int] = mapped_column(BigInteger)
    tax_bps: Mapped[int] = mapped_column(default=0)
    tax_paise: Mapped[int] = mapped_column(BigInteger, default=0)
    total_paise: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[InvoiceStatus] = mapped_column(
        str_enum(InvoiceStatus, "invoice_status"), default=InvoiceStatus.draft, index=True
    )
    issued_at: Mapped[datetime | None]
    paid_at: Mapped[datetime | None]
    voided_at: Mapped[datetime | None]
    notes: Mapped[str | None] = mapped_column(Text)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))


class InvoiceCounter(TimestampMixin, Base):
    """Gap-free sequential invoice numbers per calendar year (row-locked on use)."""

    __tablename__ = "invoice_counters"

    year: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    last_number: Mapped[int] = mapped_column(default=0)
