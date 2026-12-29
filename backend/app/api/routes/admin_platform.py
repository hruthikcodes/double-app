"""Admin only: how the platform is doing, whether the server is healthy, and the places in it."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Request, Response, status

from app.api.deps import AdminUser, DbSession, client_ip
from app.models import City, Locality
from app.schemas.geo import AreaIn, AreaUse, CityIn, CityOut, CityUse, LocalityOut
from app.schemas.insights import Insights, SystemOut
from app.services import insights, places, system

router = APIRouter(prefix="/admin", tags=["admin: platform"])


@router.get("/insights", response_model=Insights)
def get_insights(
    _: AdminUser, db: DbSession, days: Annotated[int, Query(ge=1, le=366)] = 30
) -> Insights:
    return insights.build(db, days)


@router.get("/system", response_model=SystemOut)
def get_system(_: AdminUser, db: DbSession) -> SystemOut:
    return system.health(db)


# ---- cities and areas ------------------------------------------------------------------------


@router.get("/cities", response_model=list[CityUse])
def list_cities(_: AdminUser, db: DbSession) -> list[CityUse]:
    return places.cities(db)


@router.post("/cities", response_model=CityOut, status_code=status.HTTP_201_CREATED)
def add_city(body: CityIn, request: Request, admin: AdminUser, db: DbSession) -> City:
    city = places.add_city(db, admin, body, client_ip(request))
    db.commit()
    return city


@router.patch("/cities/{city_id}", response_model=CityOut)
def rename_city(
    city_id: uuid.UUID, body: CityIn, request: Request, admin: AdminUser, db: DbSession
) -> City:
    city = places.get_city(db, city_id)
    places.rename(db, admin, city, body, client_ip(request))
    db.commit()
    return city


@router.delete("/cities/{city_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_city(city_id: uuid.UUID, request: Request, admin: AdminUser, db: DbSession) -> Response:
    places.remove(db, admin, places.get_city(db, city_id), client_ip(request))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/cities/{city_id}/areas", response_model=list[AreaUse])
def list_areas(city_id: uuid.UUID, _: AdminUser, db: DbSession) -> list[AreaUse]:
    return places.areas(db, city_id)


@router.post(
    "/cities/{city_id}/areas", response_model=LocalityOut, status_code=status.HTTP_201_CREATED
)
def add_area(
    city_id: uuid.UUID, body: AreaIn, request: Request, admin: AdminUser, db: DbSession
) -> Locality:
    area = places.add_area(db, admin, places.get_city(db, city_id), body, client_ip(request))
    db.commit()
    return area


@router.patch("/areas/{area_id}", response_model=LocalityOut)
def rename_area(
    area_id: uuid.UUID, body: AreaIn, request: Request, admin: AdminUser, db: DbSession
) -> Locality:
    area = places.get_area(db, area_id)
    places.rename(db, admin, area, body, client_ip(request))
    db.commit()
    return area


@router.delete("/areas/{area_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_area(area_id: uuid.UUID, request: Request, admin: AdminUser, db: DbSession) -> Response:
    places.remove(db, admin, places.get_area(db, area_id), client_ip(request))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
