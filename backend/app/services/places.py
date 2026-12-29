"""The cities and areas people choose from. Admins add new ones as NextBanyan grows."""

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import conflict, not_found
from app.models import (
    Branch,
    Campaign,
    City,
    InfluencerProfile,
    LaunchCampaign,
    Locality,
    User,
)
from app.schemas.geo import AreaIn, AreaUse, CityIn, CityUse
from app.services import audit

Place = City | Locality


def cities(db: Session) -> list[CityUse]:
    def count(stmt: Any) -> dict[uuid.UUID, int]:
        return dict(db.execute(stmt).all())

    areas = count(select(Locality.city_id, func.count()).group_by(Locality.city_id))
    branches = count(
        select(Locality.city_id, func.count())
        .join(Branch, Branch.locality_id == Locality.id)
        .group_by(Locality.city_id)
    )
    home = InfluencerProfile.home_city_id
    creators = count(select(home, func.count()).where(home.is_not(None)).group_by(home))
    return [
        CityUse(
            id=c.id,
            name=c.name,
            state=c.state,
            areas=areas.get(c.id, 0),
            branches=branches.get(c.id, 0),
            creators=creators.get(c.id, 0),
        )
        for c in db.scalars(select(City).order_by(func.lower(City.name)))
    ]


def areas(db: Session, city_id: uuid.UUID) -> list[AreaUse]:
    rows = db.execute(
        select(Locality, func.count(Branch.id))
        .outerjoin(Branch, Branch.locality_id == Locality.id)
        .where(Locality.city_id == city_id)
        .group_by(Locality.id)
        .order_by(func.lower(Locality.name))
    ).unique()
    return [AreaUse(id=a.id, name=a.name, branches=n) for a, n in rows]


def get_city(db: Session, city_id: uuid.UUID) -> City:
    city = db.get(City, city_id)
    if city is None:
        raise not_found("City")
    return city


def get_area(db: Session, area_id: uuid.UUID) -> Locality:
    area = db.get(Locality, area_id)
    if area is None:
        raise not_found("Area")
    return area


def _full_name(place: Place) -> str:
    return f"{place.name}, {place.state if isinstance(place, City) else place.city.name}"


def _record(
    db: Session, admin: User, action: str, place: Place, ip: str | None, **data: str
) -> None:
    audit.record(
        db,
        actor_id=admin.id,
        action=f"place.{action}",
        entity_type="city" if isinstance(place, City) else "area",
        entity_id=place.id,
        data={"name": _full_name(place), **data},
        ip=ip,
    )


def _save(db: Session, place: Place) -> None:
    """Refuses a second one with the same name. Capitals make no difference: "kondapur" is
    Kondapur."""
    if isinstance(place, City):
        same = select(City.id).where(
            func.lower(City.name) == place.name.lower(),
            func.lower(City.state) == place.state.lower(),
        )
    else:
        same = select(Locality.id).where(
            func.lower(Locality.name) == place.name.lower(), Locality.city_id == place.city.id
        )
    exists = conflict(f"{_full_name(place)} is already in the list.", code="place_exists")
    if any(other != place.id for other in db.scalars(same)):
        raise exists
    db.add(place)
    try:
        with db.begin_nested():
            db.flush()
    except IntegrityError as exc:  # someone else added it just now
        raise exists from exc


def add_city(db: Session, admin: User, data: CityIn, ip: str | None) -> City:
    city = City(name=data.name, state=data.state)
    _save(db, city)
    _record(db, admin, "added", city, ip)
    return city


def add_area(db: Session, admin: User, city: City, data: AreaIn, ip: str | None) -> Locality:
    area = Locality(name=data.name, city=city)
    _save(db, area)
    _record(db, admin, "added", area, ip)
    return area


def rename(db: Session, admin: User, place: Place, data: CityIn | AreaIn, ip: str | None) -> None:
    """Everyone who chose the place sees its new name."""
    old = _full_name(place)
    for field, value in data.model_dump().items():
        setattr(place, field, value)
    if _full_name(place) == old:
        return
    _save(db, place)
    _record(db, admin, "renamed", place, ip, old_name=old)


def remove(db: Session, admin: User, place: Place, ip: str | None) -> None:
    in_use = conflict(
        f"{place.name} is being used, so it can't be removed. You can rename it.",
        code="place_in_use",
    )
    # Campaigns keep the places they aim at in a list, which the database can't check for us.
    if isinstance(place, City):
        aimed_at = select(LaunchCampaign.id).where(
            LaunchCampaign.target_city_ids.contains([place.id])
        )
    else:
        aimed_at = select(Campaign.id).where(Campaign.target_locality_ids.contains([place.id]))
    if db.scalar(aimed_at.limit(1)) is not None:
        raise in_use
    _record(db, admin, "removed", place, ip)
    try:
        with db.begin_nested():
            db.delete(place)
            db.flush()
    except IntegrityError as exc:
        raise in_use from exc
