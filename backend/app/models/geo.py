import uuid

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, IdMixin, TimestampMixin


class City(IdMixin, TimestampMixin, Base):
    __tablename__ = "cities"
    __table_args__ = (UniqueConstraint("name", "state"),)

    name: Mapped[str] = mapped_column(String(80))
    state: Mapped[str] = mapped_column(String(80))


class Locality(IdMixin, TimestampMixin, Base):
    __tablename__ = "localities"
    __table_args__ = (UniqueConstraint("city_id", "name"),)

    city_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cities.id"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    lat: Mapped[float | None]
    lng: Mapped[float | None]

    city: Mapped[City] = relationship(lazy="joined")
