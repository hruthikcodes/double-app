import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, IdMixin, TimestampMixin, str_enum
from app.models.enums import AgeBracket, Platform, VerificationStatus

SHARE_CHECK = "share_bps >= 0 AND share_bps <= 10000"


class InfluencerProfile(IdMixin, TimestampMixin, Base):
    __tablename__ = "influencer_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    display_name: Mapped[str] = mapped_column(String(80))
    handle: Mapped[str] = mapped_column(String(40), unique=True)
    platform: Mapped[Platform] = mapped_column(str_enum(Platform, "platform"))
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

    city_shares: Mapped[list["AudienceCityShare"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )
    locality_shares: Mapped[list["AudienceLocalityShare"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )
    age_shares: Mapped[list["AudienceAgeShare"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )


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
