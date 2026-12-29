import uuid
from typing import Annotated

from pydantic import AfterValidator, BaseModel, StringConstraints

from app.schemas.common import ORMModel

PlaceName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=2, max_length=80),
    AfterValidator(lambda name: " ".join(name.split())),
]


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


class CityIn(BaseModel):
    name: PlaceName
    state: PlaceName


class AreaIn(BaseModel):
    name: PlaceName


class CityUse(CityOut):
    areas: int
    branches: int
    creators: int


class AreaUse(ORMModel):
    id: uuid.UUID
    name: str
    branches: int
