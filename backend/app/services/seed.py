"""The first cities, Hyderabad's areas and the platform settings. Safe to run again."""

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
    """The first places, only while there are none: after that they're the admins' to change, and
    one they removed or renamed mustn't come back with the next deploy."""
    result = SeedResult()
    if db.scalar(select(City.id).limit(1)) is None:
        cities = {name: City(name=name, state=state) for name, state in CITIES}
        areas = [
            Locality(city=cities["Hyderabad"], name=name, lat=lat, lng=lng)
            for name, lat, lng in HYDERABAD_LOCALITIES
        ]
        db.add_all([*cities.values(), *areas])
        result.cities, result.localities = len(cities), len(areas)

    result.settings = platform_settings.seed_defaults(db)
    db.commit()
    return result
