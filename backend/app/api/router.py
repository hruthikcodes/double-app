from fastapi import APIRouter

from app.api.routes import admin, auth, businesses, geo, influencers, notifications

api_router = APIRouter(prefix="/api/v1")
for module in (auth, geo, businesses, influencers, notifications, admin):
    api_router.include_router(module.router)
