import uuid

from app.schemas.common import ORMModel


class CityOut(ORMModel):
    id: uuid.UUID
    name: str
    state: str


class LocalityOut(ORMModel):
    id: uuid.UUID
    name: str
    city_id: uuid.UUID
    lat: float | None
    lng: float | None
    city: CityOut
