"""Businesses, branches and staff."""

import secrets
import uuid

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import AppError, conflict, not_found
from app.models import Branch, BranchStaff, Business, Campaign, Locality, User
from app.models.enums import BusinessStatus, PricingPlan, Role
from app.schemas.business import (
    AdminBusinessCreate,
    AdminBusinessListItem,
    BranchIn,
    BranchUpdate,
    BusinessIn,
    BusinessUpdate,
    StaffIn,
    StaffOut,
    StaffUpdate,
)
from app.schemas.common import PageParams
from app.services import audit
from app.services.auth import create_user


def _require_locality(db: Session, locality_id: uuid.UUID) -> Locality:
    locality = db.get(Locality, locality_id)
    if locality is None:
        raise AppError(422, "validation_error", "Choose an area from the list.")
    return locality


def create_business(db: Session, owner: User, data: BusinessIn) -> Business:
    existing = db.scalar(select(Business.id).where(Business.owner_user_id == owner.id))
    if existing is not None:
        raise conflict("You already have a business on NextBanyan.", code="business_exists")
    business = Business(owner_user_id=owner.id, **data.model_dump())
    db.add(business)
    db.flush()
    return business


def update_business(db: Session, business: Business, data: BusinessUpdate) -> Business:
    for field, value in data.model_dump(exclude_unset=True).items():
        if field in {"name", "category"} and value is None:
            continue
        setattr(business, field, value)
    return business


def add_branch(db: Session, business: Business, data: BranchIn) -> Branch:
    _require_locality(db, data.locality_id)
    branch = Branch(business_id=business.id, **data.model_dump())
    db.add(branch)
    db.flush()
    return branch


def update_branch(db: Session, branch: Branch, data: BranchUpdate) -> Branch:
    changes = data.model_dump(exclude_unset=True)
    if changes.get("locality_id") is not None:
        _require_locality(db, changes["locality_id"])
    for field, value in changes.items():
        if value is not None:
            setattr(branch, field, value)
    return branch


def set_pricing_plan(
    db: Session, branch: Branch, plan: PricingPlan, actor: User, ip: str | None
) -> Branch:
    if branch.pricing_plan != plan:
        audit.record(
            db,
            actor_id=actor.id,
            action="branch.pricing_plan_changed",
            entity_type="branch",
            entity_id=branch.id,
            data={"old": branch.pricing_plan.value, "new": plan.value},
            ip=ip,
        )
        branch.pricing_plan = plan
    return branch


def set_business_status(
    db: Session, business: Business, status: BusinessStatus, actor: User, ip: str | None
) -> Business:
    if business.status != status:
        audit.record(
            db,
            actor_id=actor.id,
            action="business.status_changed",
            entity_type="business",
            entity_id=business.id,
            data={"old": business.status.value, "new": status.value},
            ip=ip,
        )
        business.status = status
    return business


# ---- staff -----------------------------------------------------------------------------------


def _business_branch_ids(db: Session, business: Business) -> set[uuid.UUID]:
    return set(db.scalars(select(Branch.id).where(Branch.business_id == business.id)))


def _validate_branches(db: Session, business: Business, branch_ids: list[uuid.UUID]) -> None:
    unknown = set(branch_ids) - _business_branch_ids(db, business)
    if unknown:
        raise AppError(422, "validation_error", "Pick branches that belong to your business.")


def _staff_out(db: Session, user: User, business: Business) -> StaffOut:
    branch_ids = list(
        db.scalars(
            select(BranchStaff.branch_id)
            .join(Branch, Branch.id == BranchStaff.branch_id)
            .where(BranchStaff.user_id == user.id, Branch.business_id == business.id)
        )
    )
    return StaffOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        last_login_at=user.last_login_at,
        branch_ids=branch_ids,
    )


def list_staff(db: Session, business: Business) -> list[StaffOut]:
    users = db.scalars(
        select(User)
        .join(BranchStaff, BranchStaff.user_id == User.id)
        .join(Branch, Branch.id == BranchStaff.branch_id)
        .where(Branch.business_id == business.id)
        .distinct()
        .order_by(User.full_name)
    ).all()
    return [_staff_out(db, u, business) for u in users]


def staff_member(db: Session, business: Business, user_id: uuid.UUID) -> User:
    user = db.scalar(
        select(User)
        .join(BranchStaff, BranchStaff.user_id == User.id)
        .join(Branch, Branch.id == BranchStaff.branch_id)
        .where(User.id == user_id, Branch.business_id == business.id)
        .limit(1)
    )
    if user is None or user.role != Role.business_staff:
        raise not_found("Staff member")
    return user


def add_staff(db: Session, business: Business, data: StaffIn) -> StaffOut:
    _validate_branches(db, business, data.branch_ids)
    user = create_user(
        db,
        email=data.email,
        password=data.password,
        full_name=data.full_name,
        role=Role.business_staff,
    )
    for branch_id in set(data.branch_ids):
        db.add(BranchStaff(branch_id=branch_id, user_id=user.id))
    db.flush()
    return _staff_out(db, user, business)


def update_staff(db: Session, business: Business, user: User, data: StaffUpdate) -> StaffOut:
    from app.core.security import hash_password
    from app.services.auth import revoke_all_for_user

    if data.full_name is not None:
        user.full_name = data.full_name
    if data.is_active is not None:
        user.is_active = data.is_active
        if not data.is_active:
            revoke_all_for_user(db, user.id)
    if data.password is not None:
        user.password_hash = hash_password(data.password)
        revoke_all_for_user(db, user.id)
    if data.branch_ids is not None:
        _validate_branches(db, business, data.branch_ids)
        db.execute(
            delete(BranchStaff).where(
                BranchStaff.user_id == user.id,
                BranchStaff.branch_id.in_(_business_branch_ids(db, business)),
            )
        )
        for branch_id in set(data.branch_ids):
            db.add(BranchStaff(branch_id=branch_id, user_id=user.id))
    db.flush()
    return _staff_out(db, user, business)


def remove_staff(db: Session, business: Business, user: User) -> None:
    from app.services.auth import revoke_all_for_user

    db.execute(
        delete(BranchStaff).where(
            BranchStaff.user_id == user.id,
            BranchStaff.branch_id.in_(_business_branch_ids(db, business)),
        )
    )
    user.is_active = False
    revoke_all_for_user(db, user.id)


# ---- admin ------------------------------------------------------------------------------------


def admin_create_business(
    db: Session, data: AdminBusinessCreate, actor: User, ip: str | None
) -> tuple[Business, User, str]:
    from app.core.validators import normalize_indian_phone

    password = secrets.token_urlsafe(10)
    owner = create_user(
        db,
        email=data.owner_email,
        password=password,
        full_name=data.owner_name,
        role=Role.business_owner,
        phone=normalize_indian_phone(data.owner_phone) if data.owner_phone else None,
    )
    business = create_business(db, owner, data.business)
    add_branch(db, business, data.branch)
    audit.record(
        db,
        actor_id=actor.id,
        action="business.created_by_admin",
        entity_type="business",
        entity_id=business.id,
        data={"owner_email": owner.email, "name": business.name},
        ip=ip,
    )
    return business, owner, password


def admin_list(
    db: Session, params: PageParams, q: str | None, status: BusinessStatus | None
) -> tuple[list[AdminBusinessListItem], int]:
    branch_count = (
        select(func.count())
        .select_from(Branch)
        .where(Branch.business_id == Business.id)
        .scalar_subquery()
    )
    campaign_count = (
        select(func.count())
        .select_from(Campaign)
        .where(Campaign.business_id == Business.id)
        .scalar_subquery()
    )
    stmt = select(Business, User, branch_count, campaign_count).join(
        User, User.id == Business.owner_user_id
    )
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Business.name.ilike(like), User.email.ilike(like)))
    if status is not None:
        stmt = stmt.where(Business.status == status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(
        stmt.order_by(Business.created_at.desc()).limit(params.page_size).offset(params.offset)
    ).all()
    items = [
        AdminBusinessListItem(
            id=b.id,
            name=b.name,
            category=b.category,
            status=b.status,
            owner_email=u.email,
            owner_name=u.full_name,
            branch_count=bc,
            campaign_count=cc,
            created_at=b.created_at,
        )
        for b, u, bc, cc in rows
    ]
    return items, total
