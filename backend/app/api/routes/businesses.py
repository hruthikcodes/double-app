import uuid

from fastapi import APIRouter, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import DbSession, OwnerOrAdmin, OwnerUser, client_ip
from app.models import Branch, Business
from app.schemas.business import (
    BranchIn,
    BranchOut,
    BranchUpdate,
    BusinessIn,
    BusinessOut,
    BusinessUpdate,
    StaffIn,
    StaffOut,
    StaffUpdate,
)
from app.services import access
from app.services import businesses as svc

router = APIRouter(tags=["businesses"])


def business_out(db: Session, business: Business) -> BusinessOut:
    branches = db.scalars(
        select(Branch).where(Branch.business_id == business.id).order_by(Branch.created_at)
    ).all()
    return BusinessOut(
        id=business.id,
        owner_user_id=business.owner_user_id,
        name=business.name,
        category=business.category,
        description=business.description,
        logo_url=business.logo_url,
        gstin=business.gstin,
        status=business.status,
        created_at=business.created_at,
        branches=[BranchOut.model_validate(b) for b in branches],
    )


@router.post("/businesses", response_model=BusinessOut, status_code=status.HTTP_201_CREATED)
def create_business(
    body: BusinessIn, request: Request, user: OwnerUser, db: DbSession
) -> BusinessOut:
    business = svc.create_business(db, user, body, user, client_ip(request))
    db.commit()
    return business_out(db, business)


@router.get("/businesses/me", response_model=BusinessOut)
def my_business(user: OwnerUser, db: DbSession) -> BusinessOut:
    return business_out(db, access.my_business(db, user))


@router.get("/businesses/{business_id}", response_model=BusinessOut)
def get_business(business_id: uuid.UUID, user: OwnerOrAdmin, db: DbSession) -> BusinessOut:
    return business_out(db, access.business_for(db, user, business_id))


@router.patch("/businesses/{business_id}", response_model=BusinessOut)
def update_business(
    business_id: uuid.UUID,
    body: BusinessUpdate,
    request: Request,
    user: OwnerOrAdmin,
    db: DbSession,
) -> BusinessOut:
    business = access.business_for(db, user, business_id)
    svc.update_business(db, business, body, user, client_ip(request))
    db.commit()
    return business_out(db, business)


@router.post(
    "/businesses/{business_id}/branches",
    response_model=BranchOut,
    status_code=status.HTTP_201_CREATED,
)
def add_branch(
    business_id: uuid.UUID, body: BranchIn, request: Request, user: OwnerOrAdmin, db: DbSession
) -> Branch:
    business = access.business_for(db, user, business_id)
    branch = svc.add_branch(db, business, body, user, client_ip(request))
    db.commit()
    db.refresh(branch)
    return branch


@router.patch("/branches/{branch_id}", response_model=BranchOut)
def update_branch(
    branch_id: uuid.UUID, body: BranchUpdate, request: Request, user: OwnerOrAdmin, db: DbSession
) -> Branch:
    branch = access.branch_for(db, user, branch_id)
    svc.update_branch(db, branch, body, user, client_ip(request))
    db.commit()
    db.refresh(branch)
    return branch


@router.get("/businesses/{business_id}/staff", response_model=list[StaffOut])
def list_staff(business_id: uuid.UUID, user: OwnerOrAdmin, db: DbSession) -> list[StaffOut]:
    return svc.list_staff(db, access.business_for(db, user, business_id))


@router.post(
    "/businesses/{business_id}/staff",
    response_model=StaffOut,
    status_code=status.HTTP_201_CREATED,
)
def add_staff(
    business_id: uuid.UUID, body: StaffIn, request: Request, user: OwnerOrAdmin, db: DbSession
) -> StaffOut:
    business = access.business_for(db, user, business_id)
    out = svc.add_staff(db, business, body, user, client_ip(request))
    db.commit()
    return out


@router.patch("/businesses/{business_id}/staff/{user_id}", response_model=StaffOut)
def update_staff(
    business_id: uuid.UUID,
    user_id: uuid.UUID,
    body: StaffUpdate,
    request: Request,
    user: OwnerOrAdmin,
    db: DbSession,
) -> StaffOut:
    business = access.business_for(db, user, business_id)
    member = svc.staff_member(db, business, user_id)
    out = svc.update_staff(db, business, member, body, user, client_ip(request))
    db.commit()
    return out


@router.delete("/businesses/{business_id}/staff/{user_id}", status_code=204)
def remove_staff(
    business_id: uuid.UUID,
    user_id: uuid.UUID,
    request: Request,
    user: OwnerOrAdmin,
    db: DbSession,
) -> Response:
    business = access.business_for(db, user, business_id)
    member = svc.staff_member(db, business, user_id)
    svc.remove_staff(db, business, member, user, client_ip(request))
    db.commit()
    return Response(status_code=204)
