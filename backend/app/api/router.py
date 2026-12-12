from fastapi import APIRouter

from app.api.routes import (
    admin,
    auth,
    businesses,
    campaigns,
    deals,
    geo,
    influencers,
    invoices,
    launch,
    notifications,
    offers,
    public,
    redeem,
    reports,
    settlements,
    tracking,
)

api_router = APIRouter(prefix="/api/v1")
for module in (
    auth,
    geo,
    businesses,
    influencers,
    campaigns,
    deals,
    offers,
    redeem,
    reports,
    settlements,
    invoices,
    launch,
    tracking,
    public,
    notifications,
    admin,
):
    api_router.include_router(module.router)
