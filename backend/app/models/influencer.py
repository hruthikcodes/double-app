import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, IdMixin, TimestampMixin, str_enum
from app.models.enums import (
    AccountType,
    AgeBracket,
    ContentRating,
    Platform,
    VerificationStatus,
)

SHARE_CHECK = "share_bps >= 0 AND share_bps <= 10000"


class InfluencerProfile(IdMixin, TimestampMixin, Base):
    """A creator account: a personal influencer, a page (meme, movie, city, college…) or a meme
    designer. Designers have a portfolio instead of an audience; `rate_post_paise` is their price
    per design.

    Rates and reach are self-reported; matching prefers reach confirmed on past Launch Campaign
    bookings once there is enough of it.
    """

    __tablename__ = "influencer_profiles"
    __table_args__ = (
        CheckConstraint(
            "(median_reach IS NULL OR median_reach >= 0)"
            " AND (avg_shares IS NULL OR avg_shares >= 0)",
            name="stats_nonneg",
        ),
        CheckConstraint(
            "(rate_post_paise IS NULL OR rate_post_paise >= 0)"
            " AND (rate_story_paise IS NULL OR rate_story_paise >= 0)"
            " AND (rate_reel_paise IS NULL OR rate_reel_paise >= 0)",
            name="rates_nonneg",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    display_name: Mapped[str] = mapped_column(String(80))
    handle: Mapped[str] = mapped_column(String(40), unique=True)
    platform: Mapped[Platform] = mapped_column(str_enum(Platform, "platform"))
    account_type: Mapped[AccountType] = mapped_column(
        str_enum(AccountType, "account_type"),
        default=AccountType.influencer,
        server_default=AccountType.influencer.value,
        index=True,
    )
    languages: Mapped[list[str]] = mapped_column(
        ARRAY(String(16)), default=list, server_default=text("'{}'")
    )
    content_rating: Mapped[ContentRating] = mapped_column(
        str_enum(ContentRating, "content_rating"),
        default=ContentRating.general,
        server_default=ContentRating.general.value,
    )
    median_reach: Mapped[int | None]  # median reach of recent posts (self-reported)
    avg_shares: Mapped[int | None]  # average shares per post (self-reported)
    rate_post_paise: Mapped[int | None] = mapped_column(BigInteger)  # usual price: feed post/meme
    rate_story_paise: Mapped[int | None] = mapped_column(BigInteger)
    rate_reel_paise: Mapped[int | None] = mapped_column(BigInteger)
    payout_upi: Mapped[str | None] = mapped_column(String(100))  # shown to admins only
    # Ownership check: the creator puts this code in their bio; an admin confirms it's there.
    ownership_code: Mapped[str | None] = mapped_column(String(16), unique=True)
    ownership_verified_at: Mapped[datetime | None]
    profile_url: Mapped[str | None] = mapped_column(String(500))
    niches: Mapped[list[str]] = mapped_column(
        ARRAY(String(20)), default=list, server_default=text("'{}'")
    )
    follower_count: Mapped[int] = mapped_column(default=0)
    bio: Mapped[str | None] = mapped_column(Text)
    avatar_url: Mapped[str | None] = mapped_column(String(500))
    home_city_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("cities.id"))
    verification_status: Mapped[VerificationStatus] = mapped_column(
        str_enum(VerificationStatus, "verification_status"),
        default=VerificationStatus.pending,
        index=True,
    )
    verification_note: Mapped[str | None] = mapped_column(Text)
    insights_screenshot_path: Mapped[str | None] = mapped_column(String(300))
    submitted_at: Mapped[datetime | None]  # set when the insights screenshot is uploaded
    verified_at: Mapped[datetime | None]
    # The self-reported numbers when the team last approved them; large rises are checked again.
    approved_numbers: Mapped[dict[str, Any] | None]

    city_shares: Mapped[list["AudienceCityShare"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )
    locality_shares: Mapped[list["AudienceLocalityShare"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )
    age_shares: Mapped[list["AudienceAgeShare"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )
    portfolio: Mapped[list["PortfolioImage"]] = relationship(
        cascade="all, delete-orphan", order_by="PortfolioImage.created_at"
    )

    @property
    def is_designer(self) -> bool:
        return self.account_type == AccountType.designer


class PortfolioImage(IdMixin, TimestampMixin, Base):
    """A sample of a designer's work. The NextBanyan team sees every one before brands do."""

    __tablename__ = "portfolio_images"

    influencer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("influencer_profiles.id", ondelete="CASCADE"), index=True
    )
    path: Mapped[str] = mapped_column(String(300))


class AudienceCityShare(IdMixin, TimestampMixin, Base):
    __tablename__ = "audience_city_shares"
    __table_args__ = (
        UniqueConstraint("influencer_id", "city_id"),
        CheckConstraint(SHARE_CHECK, name="share_range"),
    )

    influencer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("influencer_profiles.id", ondelete="CASCADE"), index=True
    )
    city_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cities.id"))
    share_bps: Mapped[int]


class AudienceLocalityShare(IdMixin, TimestampMixin, Base):
    __tablename__ = "audience_locality_shares"
    __table_args__ = (
        UniqueConstraint("influencer_id", "locality_id"),
        CheckConstraint(SHARE_CHECK, name="share_range"),
    )

    influencer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("influencer_profiles.id", ondelete="CASCADE"), index=True
    )
    locality_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("localities.id"), index=True)
    share_bps: Mapped[int]


class AudienceAgeShare(IdMixin, TimestampMixin, Base):
    __tablename__ = "audience_age_shares"
    __table_args__ = (
        UniqueConstraint("influencer_id", "bracket"),
        CheckConstraint(SHARE_CHECK, name="share_range"),
    )

    influencer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("influencer_profiles.id", ondelete="CASCADE"), index=True
    )
    bracket: Mapped[AgeBracket] = mapped_column(str_enum(AgeBracket, "age_bracket"))
    share_bps: Mapped[int]
