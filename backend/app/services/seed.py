"""Idempotent reference-data seeding: cities, Hyderabad localities, platform settings."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data.geo import CITIES, HYDERABAD_LOCALITIES
from app.models import City, Locality
from app.services import platform_settings


@dataclass
class SeedResult:
    cities: int = 0
    localities: int = 0
    settings: int = 0


def seed_reference_data(db: Session) -> SeedResult:
    result = SeedResult()
    by_name: dict[str, City] = {c.name: c for c in db.scalars(select(City))}
    for name, state in CITIES:
        if name not in by_name:
            city = City(name=name, state=state)
            db.add(city)
            by_name[name] = city
            result.cities += 1
    db.flush()

    hyderabad = by_name["Hyderabad"]
    existing = set(db.scalars(select(Locality.name).where(Locality.city_id == hyderabad.id)))
    for name, lat, lng in HYDERABAD_LOCALITIES:
        if name not in existing:
            db.add(Locality(city_id=hyderabad.id, name=name, lat=lat, lng=lng))
            result.localities += 1

    result.settings = platform_settings.seed_defaults(db)
    db.commit()
    return result
