import uuid

from sqlalchemy import ForeignKey, String, Text, UniqueConstraint, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, IdMixin, TimestampMixin, str_enum
from app.models.enums import BusinessCategory, BusinessStatus, PricingPlan
from app.models.geo import Locality


class Business(IdMixin, TimestampMixin, Base):
    __tablename__ = "businesses"

    owner_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    category: Mapped[BusinessCategory] = mapped_column(
        str_enum(BusinessCategory, "business_category")
    )
    description: Mapped[str | None] = mapped_column(Text)
    logo_url: Mapped[str | None] = mapped_column(String(500))
    gstin: Mapped[str | None] = mapped_column(String(15))
    status: Mapped[BusinessStatus] = mapped_column(
        str_enum(BusinessStatus, "business_status"), default=BusinessStatus.active
    )

    branches: Mapped[list["Branch"]] = relationship(
        back_populates="business", order_by="Branch.created_at"
    )


class Branch(IdMixin, TimestampMixin, Base):
    __tablename__ = "branches"

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    address: Mapped[str] = mapped_column(String(300))
    locality_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("localities.id"), index=True)
    pricing_plan: Mapped[PricingPlan] = mapped_column(
        str_enum(PricingPlan, "pricing_plan"), default=PricingPlan.per_bill
    )
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())

    business: Mapped[Business] = relationship(back_populates="branches")
    locality: Mapped[Locality] = relationship(lazy="joined")


class BranchStaff(IdMixin, TimestampMixin, Base):
    __tablename__ = "branch_staff"
    __table_args__ = (UniqueConstraint("branch_id", "user_id"),)

    branch_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("branches.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
