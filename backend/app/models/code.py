import uuid
from datetime import datetime

from sqlalchemy import BigInteger, ForeignKey, Index, String, Text, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, IdMixin, TimestampMixin, str_enum
from app.models.business import Branch
from app.models.campaign import Deal
from app.models.enums import CodeStatus, PricingPlan, RedemptionStatus


class OfferCode(IdMixin, TimestampMixin, Base):
    __tablename__ = "offer_codes"
    __table_args__ = (Index("ix_offer_codes_deal_issued", "deal_id", "issued_at"),)

    deal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("deals.id", ondelete="CASCADE"))
    code: Mapped[str] = mapped_column(String(16), unique=True)
    status: Mapped[CodeStatus] = mapped_column(
        str_enum(CodeStatus, "code_status"), default=CodeStatus.issued, index=True
    )
    issued_at: Mapped[datetime]
    expires_at: Mapped[datetime]
    redeemed_at: Mapped[datetime | None]
    phone_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    ip_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    ua_hash: Mapped[str | None] = mapped_column(String(64))

    deal: Mapped[Deal] = relationship(lazy="joined")


class Redemption(IdMixin, TimestampMixin, Base):
    """A code linked to a paid bill. `created_at` is the redemption time.

    `commission_bps` and `pricing_plan` are snapshots taken at redemption so later changes to the
    deal or branch never alter old bills.
    """

    __tablename__ = "redemptions"
    __table_args__ = (
        Index(
            "uq_redemptions_branch_bill_active",
            "branch_id",
            "bill_number",
            unique=True,
            postgresql_where=text("status <> 'rejected'"),
        ),
        Index("ix_redemptions_campaign_status", "campaign_id", "status"),
    )

    code_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("offer_codes.id"), unique=True)
    deal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("deals.id"), index=True)
    campaign_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("campaigns.id"))
    branch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("branches.id"), index=True)
    redeemed_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    bill_number: Mapped[str] = mapped_column(String(40))
    bill_amount_paise: Mapped[int] = mapped_column(BigInteger)
    commission_bps: Mapped[int]
    commission_paise: Mapped[int] = mapped_column(BigInteger)
    double_fee_paise: Mapped[int] = mapped_column(BigInteger)
    pricing_plan: Mapped[PricingPlan] = mapped_column(str_enum(PricingPlan, "pricing_plan"))
    status: Mapped[RedemptionStatus] = mapped_column(
        str_enum(RedemptionStatus, "redemption_status"), default=RedemptionStatus.pending
    )
    flag_reasons: Mapped[list[str]] = mapped_column(
        ARRAY(String(32)), default=list, server_default=text("'{}'")
    )
    verified_at: Mapped[datetime | None] = mapped_column(index=True)
    refunded_at: Mapped[datetime | None]
    rejected_at: Mapped[datetime | None]
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    notes: Mapped[str | None] = mapped_column(Text)
    invoice_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("invoices.id", ondelete="SET NULL"), index=True
    )

    code: Mapped[OfferCode] = relationship(lazy="joined")
    deal: Mapped[Deal] = relationship(lazy="joined")
    branch: Mapped[Branch] = relationship(lazy="joined")
