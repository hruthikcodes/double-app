import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TimestampMixin

CONNECTED = text("token IS NOT NULL")


class InstagramAccount(IdMixin, TimestampMixin, Base):
    """The Instagram account behind a page, connected by its owner logging in there.

    After they disconnect, the row stays without a token. People usually remove an app first and
    only then ask Meta to have their data deleted, and Meta sends nothing but the account's id."""

    __tablename__ = "instagram_accounts"
    __table_args__ = (
        UniqueConstraint("influencer_id", "user_id"),
        # At any time, one account behind one page.
        Index(
            "uq_instagram_accounts_page", "influencer_id", unique=True, postgresql_where=CONNECTED
        ),
        Index("uq_instagram_accounts_account", "user_id", unique=True, postgresql_where=CONNECTED),
    )

    influencer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("influencer_profiles.id", ondelete="CASCADE")
    )
    user_id: Mapped[str] = mapped_column(String(32), index=True)
    login_id: Mapped[str] = mapped_column(String(32), index=True)  # in Meta's "app removed" calls
    username: Mapped[str] = mapped_column(String(64))
    followers: Mapped[int | None]
    token: Mapped[str | None] = mapped_column(Text)  # encrypted (security.seal); None: disconnected
    token_expires_at: Mapped[datetime]
    synced_at: Mapped[datetime]
    tried_at: Mapped[datetime]  # also when it failed, so one bad account can't hold up the rest
    needs_login: Mapped[bool] = mapped_column(default=False)  # access ended; they must reconnect
