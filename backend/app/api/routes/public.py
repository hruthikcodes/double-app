"""Public endpoints: influencer profiles and the "run it for me" contact form."""

from typing import Annotated

from fastapi import APIRouter, Query, Request, Response, status
from sqlalchemy import select

from app.api.deps import DbSession, OptionalUser, client_ip
from app.core.errors import not_found
from app.core.rate_limit import limiter
from app.models import InfluencerProfile, Lead, User
from app.models.enums import Role, VerificationStatus
from app.schemas.admin import LeadIn
from app.schemas.common import Message
from app.schemas.report import PublicInfluencer, PublicPricing
from app.schemas.updates import LinkToken
from app.services import audit, notifications, platform_settings, reports, updates

router = APIRouter(tags=["public"])


@router.get("/public/influencers/{handle}", response_model=PublicInfluencer)
@limiter.limit("60/minute")
def public_influencer(
    handle: str, request: Request, db: DbSession, user: OptionalUser
) -> PublicInfluencer:
    profile = db.scalar(
        select(InfluencerProfile).where(InfluencerProfile.handle == handle.lower().lstrip("@"))
    )
    creator = db.get(User, profile.user_id) if profile else None
    if profile is None or creator is None:
        raise not_found("Profile")
    shown = profile.verification_status == VerificationStatus.verified and creator.is_active
    visible = shown or (
        user is not None and (user.role == Role.admin or user.id == profile.user_id)
    )
    if not visible:
        raise not_found("Profile")
    return reports.public_profile(db, profile)


@router.get("/public/pricing", response_model=PublicPricing)
@limiter.limit("60/minute")
def pricing(request: Request, db: DbSession) -> PublicPricing:
    """Pilot pricing for the marketing pages (new campaigns copy these values)."""
    values = platform_settings.get_all(db)
    return PublicPricing(
        fee_per_bill_paise=values["fee_per_bill_paise"], fee_cap_paise=values["fee_cap_paise"]
    )


@router.post("/public/unsubscribe", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit("30/minute")
def unsubscribe(request: Request, db: DbSession, token: Annotated[LinkToken, Query()]) -> Response:
    """Stops update emails. Our own page posts here, and so do mail apps' "Unsubscribe" buttons."""
    updates.unsubscribe(db, token)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/leads", response_model=Message, status_code=status.HTTP_201_CREATED)
@limiter.limit("5/hour")
def create_lead(body: LeadIn, request: Request, db: DbSession) -> Message:
    lead = Lead(**body.model_dump())
    db.add(lead)
    db.flush()
    notifications.notify_admins(
        db,
        "lead_received",
        f"New enquiry from {body.business_name or body.name}",
        f"{body.name} · {body.email}" + (f" · {body.city}" if body.city else ""),
        "/admin/leads",
    )
    audit.record(
        db,
        actor_id=None,
        action="lead.received",
        entity_type="lead",
        entity_id=lead.id,
        data={"name": lead.name, "business": lead.business_name, "city": lead.city},
        ip=client_ip(request),
    )
    db.commit()
    return Message(message="Thanks! The NextBanyan team will get in touch within one working day.")
