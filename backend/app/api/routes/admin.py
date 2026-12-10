"""Admin-only endpoints: influencer verification and business management."""

import uuid

from fastapi import APIRouter, Depends, Request, status

from app.api.deps import AdminUser, DbSession, client_ip
from app.api.routes.businesses import business_out
from app.core.errors import not_found
from app.models import Branch, Business, InfluencerProfile
from app.models.enums import BusinessStatus, VerificationStatus
from app.schemas.business import (
    AdminBusinessCreate,
    AdminBusinessCreated,
    AdminBusinessListItem,
    BranchOut,
    BusinessOut,
    BusinessStatusUpdate,
    PricingPlanUpdate,
)
from app.schemas.common import Page, PageParams, page_params
from app.schemas.influencer import (
    AdminInfluencerListItem,
    AdminInfluencerOut,
    VerificationDecision,
)
from app.services import businesses as business_svc
from app.services import influencers as influencer_svc

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/influencers", response_model=Page[AdminInfluencerListItem])
def list_influencers(
    _: AdminUser,
    db: DbSession,
    params: PageParams = Depends(page_params),
    status: VerificationStatus | None = None,
    q: str | None = None,
    submitted: bool = False,
) -> Page[AdminInfluencerListItem]:
    items, total = influencer_svc.admin_list(db, params, status, q, submitted)
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


def _profile(db: DbSession, profile_id: uuid.UUID) -> InfluencerProfile:
    profile = db.get(InfluencerProfile, profile_id)
    if profile is None:
        raise not_found("Influencer")
    return profile


@router.get("/influencers/{profile_id}", response_model=AdminInfluencerOut)
def get_influencer(profile_id: uuid.UUID, _: AdminUser, db: DbSession) -> AdminInfluencerOut:
    return influencer_svc.admin_profile_out(db, _profile(db, profile_id))


@router.post("/influencers/{profile_id}/verification", response_model=AdminInfluencerOut)
def decide_verification(
    profile_id: uuid.UUID,
    body: VerificationDecision,
    request: Request,
    admin: AdminUser,
    db: DbSession,
) -> AdminInfluencerOut:
    profile = _profile(db, profile_id)
    influencer_svc.decide_verification(db, profile, body, admin, client_ip(request))
    db.commit()
    return influencer_svc.admin_profile_out(db, profile)


@router.get("/businesses", response_model=Page[AdminBusinessListItem])
def list_businesses(
    _: AdminUser,
    db: DbSession,
    params: PageParams = Depends(page_params),
    q: str | None = None,
    status: BusinessStatus | None = None,
) -> Page[AdminBusinessListItem]:
    items, total = business_svc.admin_list(db, params, q, status)
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


@router.post(
    "/businesses", response_model=AdminBusinessCreated, status_code=status.HTTP_201_CREATED
)
def create_business(
    body: AdminBusinessCreate, request: Request, admin: AdminUser, db: DbSession
) -> AdminBusinessCreated:
    business, owner, password = business_svc.admin_create_business(
        db, body, admin, client_ip(request)
    )
    db.commit()
    return AdminBusinessCreated(
        business=business_out(db, business), owner_email=owner.email, temporary_password=password
    )


def _business(db: DbSession, business_id: uuid.UUID) -> Business:
    business = db.get(Business, business_id)
    if business is None:
        raise not_found("Business")
    return business


@router.patch("/businesses/{business_id}/status", response_model=BusinessOut)
def set_business_status(
    business_id: uuid.UUID,
    body: BusinessStatusUpdate,
    request: Request,
    admin: AdminUser,
    db: DbSession,
) -> BusinessOut:
    business = _business(db, business_id)
    business_svc.set_business_status(db, business, body.status, admin, client_ip(request))
    db.commit()
    return business_out(db, business)


@router.patch("/branches/{branch_id}/pricing-plan", response_model=BranchOut)
def set_pricing_plan(
    branch_id: uuid.UUID,
    body: PricingPlanUpdate,
    request: Request,
    admin: AdminUser,
    db: DbSession,
) -> Branch:
    branch = db.get(Branch, branch_id)
    if branch is None:
        raise not_found("Branch")
    business_svc.set_pricing_plan(db, branch, body.pricing_plan, admin, client_ip(request))
    db.commit()
    db.refresh(branch)
    return branch
