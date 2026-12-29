import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, String, UniqueConstraint, true
from sqlalchemy.orm import Mapped, mapped_column

from app.core import clock
from app.models.base import Base, IdMixin, TimestampMixin, str_enum
from app.models.enums import ChannelKind


class UpdateChannel(IdMixin, TimestampMixin, Base):
    """Where one person wants their notifications sent, besides the app (`services/updates.py`)."""

    __tablename__ = "update_channels"
    __table_args__ = (UniqueConstraint("user_id", "kind"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[ChannelKind] = mapped_column(str_enum(ChannelKind, "kind"))
    enabled: Mapped[bool] = mapped_column(default=True, server_default=true())
    # WhatsApp: the number they wrote to us from. Emails go to the account's own address.
    address: Mapped[str | None] = mapped_column(String(64), index=True)
    # Notifications created up to this moment have been sent (or were too old to send).
    sent_until: Mapped[datetime] = mapped_column(default=clock.now)
    last_sent_at: Mapped[datetime | None]
    failures: Mapped[int] = mapped_column(default=0, server_default="0")
    retry_at: Mapped[datetime | None]
    last_error: Mapped[str | None] = mapped_column(String(300))
    # The code that links a WhatsApp number, while we wait for it.
    link_code_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    link_code_expires_at: Mapped[datetime | None]
