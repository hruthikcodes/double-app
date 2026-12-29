import uuid

from fastapi import APIRouter
from sqlalchemy import func, select

from app.api.deps import DbSession
from app.models import City, Locality
from app.schemas.geo import CityOut, LocalityOut

router = APIRouter(prefix="/geo", tags=["geo"])


@router.get("/cities", response_model=list[CityOut])
def list_cities(db: DbSession) -> list[City]:
    return list(db.scalars(select(City).order_by(func.lower(City.name))))


@router.get("/localities", response_model=list[LocalityOut])
def list_localities(db: DbSession, city_id: uuid.UUID | None = None) -> list[Locality]:
    stmt = select(Locality).order_by(func.lower(Locality.name))
    if city_id is not None:
        stmt = stmt.where(Locality.city_id == city_id)
    return list(db.scalars(stmt))
