import uuid
from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TimestampMixin, str_enum
from app.models.enums import PaymentStatus


class OnlinePayment(IdMixin, TimestampMixin, Base):
    """A payment page someone opened at Razorpay: for one invoice, in advance for a Launch Campaign,
    or an admin's test. Once paid, the money is booked on the invoice or the campaign."""

    __tablename__ = "online_payments"
    __table_args__ = (
        CheckConstraint("amount_paise > 0", name="amount_positive"),
        CheckConstraint(
            "is_test OR invoice_id IS NOT NULL OR launch_campaign_id IS NOT NULL",
            name="pays_for_something",
        ),
    )

    invoice_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("invoices.id"), index=True)
    launch_campaign_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("launch_campaigns.id"), index=True
    )
    is_test: Mapped[bool] = mapped_column(default=False)
    amount_paise: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[PaymentStatus] = mapped_column(
        str_enum(PaymentStatus, "payment_status"), default=PaymentStatus.open, index=True
    )
    link_id: Mapped[str] = mapped_column(String(64), unique=True)
    link_url: Mapped[str] = mapped_column(String(300))
    expires_at: Mapped[datetime]
    payment_id: Mapped[str | None] = mapped_column(String(64), unique=True)  # Razorpay's reference
    method: Mapped[str | None] = mapped_column(String(32))  # upi, card, netbanking…
    paid_at: Mapped[datetime | None]
    problem: Mapped[str | None] = mapped_column(String(300))  # why paid money wasn't booked
    refunded_at: Mapped[datetime | None]  # when an admin sent that money back
    refund_reference: Mapped[str | None] = mapped_column(String(120))
    started_by_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
