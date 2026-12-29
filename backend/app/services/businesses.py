"""Businesses, branches and staff. `actor` is whoever makes the change: the owner or an admin."""

import secrets
import uuid
from typing import Any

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
from app.services.auth import create_user, revoke_all_for_user, set_password


def _record(
    db: Session,
    actor: User,
    action: str,
    on: Business | Branch | User,
    ip: str | None,
    data: dict[str, Any],
) -> None:
    kind = {Business: "business", Branch: "branch", User: "user"}[type(on)]
    audit.record(
        db,
        actor_id=actor.id,
        action=action,
        entity_type=kind,
        entity_id=on.id,
        data=data,
        ip=ip,
    )


def _require_locality(db: Session, locality_id: uuid.UUID) -> Locality:
    locality = db.get(Locality, locality_id)
    if locality is None:
        raise AppError(422, "validation_error", "Choose an area from the list.")
    return locality


def create_business(
    db: Session, owner: User, data: BusinessIn, actor: User, ip: str | None
) -> Business:
    existing = db.scalar(select(Business.id).where(Business.owner_user_id == owner.id))
    if existing is not None:
        raise conflict("You already have a business on NextBanyan.", code="business_exists")
    business = Business(owner_user_id=owner.id, **data.model_dump())
    db.add(business)
    db.flush()
    _record(
        db,
        actor,
        "business.created",
        business,
        ip,
        {"name": business.name, "category": business.category},
    )
    return business


def update_business(
    db: Session, business: Business, data: BusinessUpdate, actor: User, ip: str | None
) -> Business:
    values = {
        field: value
        for field, value in data.model_dump(exclude_unset=True).items()
        if value is not None or field not in {"name", "category"}
    }
    before = {field: getattr(business, field) for field in values}
    for field, value in values.items():
        setattr(business, field, value)
    if changed := audit.changes(before, values):
        _record(db, actor, "business.updated", business, ip, changed)
    return business


def add_branch(
    db: Session, business: Business, data: BranchIn, actor: User, ip: str | None
) -> Branch:
    area = _require_locality(db, data.locality_id)
    branch = Branch(business_id=business.id, **data.model_dump())
    db.add(branch)
    db.flush()
    _record(
        db,
        actor,
        "branch.created",
        branch,
        ip,
        {"name": branch.name, "area": area.name, "business": business.name},
    )
    return branch


def update_branch(
    db: Session, branch: Branch, data: BranchUpdate, actor: User, ip: str | None
) -> Branch:
    values = {k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None}
    before = {field: getattr(branch, field) for field in values}
    changed = audit.changes(before, values)
    if "locality_id" in values:
        area = _require_locality(db, values["locality_id"])
        if changed.pop("locality_id", None):
            changed["area"] = {"old": branch.locality.name, "new": area.name}
    for field, value in values.items():
        setattr(branch, field, value)
    if changed:
        _record(db, actor, "branch.updated", branch, ip, changed)
    return branch


def set_pricing_plan(
    db: Session, branch: Branch, plan: PricingPlan, actor: User, ip: str | None
) -> Branch:
    if branch.pricing_plan != plan:
        old, branch.pricing_plan = branch.pricing_plan, plan
        data = {"old": old, "new": plan}
        _record(db, actor, "branch.pricing_plan_changed", branch, ip, data)
    return branch


def set_business_status(
    db: Session, business: Business, status: BusinessStatus, actor: User, ip: str | None
) -> Business:
    if business.status != status:
        old, business.status = business.status, status
        data = {"old": old, "new": status}
        _record(db, actor, "business.status_changed", business, ip, data)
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


def _branch_names(db: Session, branch_ids: list[uuid.UUID]) -> list[str]:
    stmt = select(Branch.name).where(Branch.id.in_(branch_ids)).order_by(Branch.name)
    return list(db.scalars(stmt))


def add_staff(
    db: Session, business: Business, data: StaffIn, actor: User, ip: str | None
) -> StaffOut:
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
    _record(
        db,
        actor,
        "staff.added",
        user,
        ip,
        {"business": business.name, "branches": _branch_names(db, data.branch_ids)},
    )
    return _staff_out(db, user, business)


def update_staff(
    db: Session,
    business: Business,
    user: User,
    data: StaffUpdate,
    actor: User,
    ip: str | None,
) -> StaffOut:
    values = data.model_dump(include={"full_name", "is_active"}, exclude_none=True)
    changed = audit.changes({field: getattr(user, field) for field in values}, values)
    if data.full_name is not None:
        user.full_name = data.full_name
    if data.is_active is not None:
        user.is_active = data.is_active
        if not data.is_active:
            revoke_all_for_user(db, user.id)
    if data.password is not None:
        set_password(db, user, data.password)
        changed["password"] = "changed"
    if data.branch_ids is not None:
        _validate_branches(db, business, data.branch_ids)
        before = _branch_names(db, _staff_out(db, user, business).branch_ids)
        after = _branch_names(db, data.branch_ids)
        changed |= audit.changes({"branches": before}, {"branches": after})
        db.execute(
            delete(BranchStaff).where(
                BranchStaff.user_id == user.id,
                BranchStaff.branch_id.in_(_business_branch_ids(db, business)),
            )
        )
        for branch_id in set(data.branch_ids):
            db.add(BranchStaff(branch_id=branch_id, user_id=user.id))
    db.flush()
    if changed:
        _record(db, actor, "staff.updated", user, ip, {"business": business.name, **changed})
    return _staff_out(db, user, business)


def remove_staff(db: Session, business: Business, user: User, actor: User, ip: str | None) -> None:
    db.execute(
        delete(BranchStaff).where(
            BranchStaff.user_id == user.id,
            BranchStaff.branch_id.in_(_business_branch_ids(db, business)),
        )
    )
    user.is_active = False
    revoke_all_for_user(db, user.id)
    _record(db, actor, "staff.removed", user, ip, {"business": business.name})


# ---- admin ------------------------------------------------------------------------------------


def admin_create_business(
    db: Session, data: AdminBusinessCreate, actor: User, ip: str | None
) -> tuple[Business, User, str]:
    password = secrets.token_urlsafe(10)
    owner = create_user(
        db,
        email=data.owner_email,
        password=password,
        full_name=data.owner_name,
        role=Role.business_owner,
        phone=data.owner_phone,
    )
    _record(db, actor, "user.created", owner, ip, {"role": owner.role})
    business = create_business(db, owner, data.business, actor, ip)
    add_branch(db, business, data.branch, actor, ip)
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
