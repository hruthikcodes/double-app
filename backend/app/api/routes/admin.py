"""Admin-only endpoints: verification, businesses, flagged redemptions, invoices and more."""

import uuid
from collections.abc import Callable

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import func, select

from app.api.deps import AdminUser, DbSession, client_ip
from app.api.routes.businesses import business_out
from app.core.errors import AppError, DeliveryError, not_found
from app.core.rate_limit import limiter
from app.jobs import deliver
from app.jobs.verify import run_verification
from app.models import (
    Branch,
    Business,
    InfluencerProfile,
    Invoice,
    Lead,
)
from app.models.enums import (
    BusinessStatus,
    InvoiceStatus,
    LeadStatus,
    VerificationStatus,
)
from app.schemas.admin import (
    ConnectionOut,
    LeadOut,
    LeadUpdate,
    SettingOut,
    SettingsUpdate,
)
from app.schemas.business import (
    AdminBusinessCreate,
    AdminBusinessCreated,
    AdminBusinessListItem,
    BranchOut,
    BusinessOut,
    BusinessStatusUpdate,
    PricingPlanUpdate,
)
from app.schemas.common import (
    Message,
    Page,
    PageParams,
    Search,
    mentions,
    page_params,
    paginate,
)
from app.schemas.finance import InvoiceCreate, InvoiceListItem, InvoiceOut
from app.schemas.influencer import (
    AdminInfluencerListItem,
    AdminInfluencerOut,
    OwnershipDecision,
    VerificationDecision,
)
from app.schemas.launch import LaunchQueue
from app.schemas.redemption import VerifyResult
from app.schemas.report import AdminOverview, CreatorEarnings
from app.services import (
    access,
    audit,
    insights,
    instagram,
    launch_reports,
    mailer,
    platform_settings,
    razorpay,
    reports,
    updates,
)
from app.services import businesses as business_svc
from app.services import influencers as influencer_svc
from app.services import invoices as invoice_svc

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/influencers", response_model=Page[AdminInfluencerListItem])
def list_influencers(
    _: AdminUser,
    db: DbSession,
    params: PageParams = Depends(page_params),
    status: VerificationStatus | None = None,
    q: Search = None,
    submitted: bool = False,
) -> Page[AdminInfluencerListItem]:
    items, total = influencer_svc.admin_list(db, params, status, q, submitted)
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


def _profile(db: DbSession, profile_id: uuid.UUID, *, lock: bool = False) -> InfluencerProfile:
    profile = db.get(InfluencerProfile, profile_id)
    if profile is None:
        raise not_found("Influencer")
    return access.lock_row(db, profile) if lock else profile


@router.get("/influencers/{profile_id}", response_model=AdminInfluencerOut)
def get_influencer(profile_id: uuid.UUID, _: AdminUser, db: DbSession) -> AdminInfluencerOut:
    return influencer_svc.admin_profile_out(db, _profile(db, profile_id))


@router.get("/influencers/{profile_id}/earnings", response_model=CreatorEarnings)
def get_earnings(profile_id: uuid.UUID, _: AdminUser, db: DbSession) -> CreatorEarnings:
    profile = _profile(db, profile_id)
    return CreatorEarnings(
        local=reports.influencer_report(db, profile),
        launch=launch_reports.page_earnings(db, profile.id),
    )


@router.post("/influencers/{profile_id}/verification", response_model=AdminInfluencerOut)
def decide_verification(
    profile_id: uuid.UUID,
    body: VerificationDecision,
    request: Request,
    admin: AdminUser,
    db: DbSession,
) -> AdminInfluencerOut:
    profile = _profile(db, profile_id, lock=True)
    influencer_svc.decide_verification(db, profile, body, admin, client_ip(request))
    db.commit()
    return influencer_svc.admin_profile_out(db, profile)


@router.post("/influencers/{profile_id}/ownership", response_model=AdminInfluencerOut)
def decide_ownership(
    profile_id: uuid.UUID,
    body: OwnershipDecision,
    request: Request,
    admin: AdminUser,
    db: DbSession,
) -> AdminInfluencerOut:
    """Record whether the creator's BANYAN-XXXXXX code was found in their bio."""
    profile = _profile(db, profile_id, lock=True)
    influencer_svc.decide_ownership(db, profile, body, admin, client_ip(request))
    db.commit()
    return influencer_svc.admin_profile_out(db, profile)


@router.get("/businesses", response_model=Page[AdminBusinessListItem])
def list_businesses(
    _: AdminUser,
    db: DbSession,
    params: PageParams = Depends(page_params),
    q: Search = None,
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


@router.post("/jobs/verify", response_model=VerifyResult)
def run_verify_job(request: Request, admin: AdminUser, db: DbSession) -> VerifyResult:
    result = run_verification(db)
    if result is None:
        raise AppError(409, "job_running", "A verification run is already in progress.")
    audit.record(
        db,
        actor_id=admin.id,
        action="verification_job.run",
        entity_type="job",
        entity_id=None,
        data=result.model_dump(),
        ip=client_ip(request),
    )
    db.commit()
    return result


@router.get("/launch/queue", response_model=LaunchQueue)
def launch_queue(_: AdminUser, db: DbSession) -> LaunchQueue:
    """Launch Campaign work for the NextBanyan team: posts to verify, insights, held bonuses,
    payouts due (48-hour promise), disputes and campaign money."""
    return launch_reports.admin_queue(db)


@router.get("/overview", response_model=AdminOverview)
def overview(_: AdminUser, db: DbSession) -> AdminOverview:
    return insights.admin_overview(db)


def _settings_out(db: DbSession) -> list[SettingOut]:
    values = platform_settings.get_all(db)
    return [
        SettingOut(
            key=key,
            value=values[key],
            default=spec.default,
            minimum=spec.minimum,
            maximum=spec.maximum,
            label=spec.label,
            help=spec.help,
        )
        for key, spec in platform_settings.SPECS.items()
    ]


@router.get("/connections", response_model=list[ConnectionOut])
def connections(_: AdminUser) -> list[ConnectionOut]:
    """Which outside services are set up (keys live in the server's .env, never here)."""
    return [
        ConnectionOut(key=kind.value, is_on=is_on(), problem=deliver.problems.get(kind))
        for kind, is_on in deliver.SERVICES.items()
    ] + [
        ConnectionOut(
            key="razorpay",
            is_on=razorpay.enabled(),
            is_test=razorpay.is_test(),
            problem=razorpay.last_problem,
        ),
        ConnectionOut(key="instagram", is_on=instagram.enabled(), problem=instagram.last_problem),
    ]


@router.post("/connections/email/test", response_model=Message)
@limiter.limit("5/minute")
def send_test_email(request: Request, admin: AdminUser) -> Message:
    if not mailer.enabled():
        raise AppError(409, "email_off", "Email isn't set up yet.")
    try:
        mailer.send(
            mailer.Email(
                to=admin.email,
                subject="Email from NextBanyan works",
                heading="Email works",
                intro="People who confirm their address can now get updates by email.",
                button=("Open System", updates.site_url("/admin/system")),
            )
        )
    except DeliveryError as exc:
        raise AppError(502, "email_failed", f"The email wasn't sent. {exc}") from exc
    return Message(message=f"Sent to {admin.email}.")


@router.get("/settings", response_model=list[SettingOut])
def get_settings_list(_: AdminUser, db: DbSession) -> list[SettingOut]:
    return _settings_out(db)


@router.patch("/settings", response_model=list[SettingOut])
def update_settings(
    body: SettingsUpdate, request: Request, admin: AdminUser, db: DbSession
) -> list[SettingOut]:
    platform_settings.update(db, body.values, admin.id, client_ip(request))
    return _settings_out(db)


@router.get("/leads", response_model=Page[LeadOut])
def list_leads(
    _: AdminUser,
    db: DbSession,
    params: PageParams = Depends(page_params),
    q: Search = None,
    status: LeadStatus | None = None,
) -> Page[LeadOut]:
    stmt = (
        select(Lead)
        .where(mentions(q, Lead.name, Lead.business_name, Lead.email, Lead.phone))
        .order_by(Lead.created_at.desc())
    )
    if status is not None:
        stmt = stmt.where(Lead.status == status)
    rows, total = paginate(db, stmt, params)
    return Page(
        items=[LeadOut.model_validate(r) for r in rows],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


@router.patch("/leads/{lead_id}", response_model=LeadOut)
def update_lead(
    lead_id: uuid.UUID, body: LeadUpdate, request: Request, admin: AdminUser, db: DbSession
) -> LeadOut:
    lead = db.get(Lead, lead_id)
    if lead is None:
        raise not_found("Lead")
    changes = body.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(lead, key, value)
    audit.record(
        db,
        actor_id=admin.id,
        action="lead.updated",
        entity_type="lead",
        entity_id=lead.id,
        data={k: str(v) for k, v in changes.items()},
        ip=client_ip(request),
    )
    db.commit()
    return LeadOut.model_validate(lead)


@router.post("/invoices", response_model=InvoiceOut, status_code=status.HTTP_201_CREATED)
def create_invoice(
    body: InvoiceCreate, request: Request, admin: AdminUser, db: DbSession
) -> InvoiceOut:
    invoice = invoice_svc.generate(db, admin, body, client_ip(request))
    db.commit()
    return invoice_svc.invoice_out(db, invoice)


@router.get("/invoices", response_model=Page[InvoiceListItem])
def list_invoices(
    _: AdminUser,
    db: DbSession,
    params: PageParams = Depends(page_params),
    q: Search = None,
    business_id: uuid.UUID | None = None,
    status: InvoiceStatus | None = None,
    launch_campaign_id: uuid.UUID | None = None,
) -> Page[InvoiceListItem]:
    stmt = (
        select(Invoice, Business.name)
        .join(Business, Business.id == Invoice.business_id)
        .where(mentions(q, Invoice.number, Business.name))
        .order_by(Invoice.created_at.desc())
    )
    if business_id is not None:
        stmt = stmt.where(Invoice.business_id == business_id)
    if status is not None:
        stmt = stmt.where(Invoice.status == status)
    if launch_campaign_id is not None:
        stmt = stmt.where(Invoice.launch_campaign_id == launch_campaign_id)
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    rows = db.execute(stmt.limit(params.page_size).offset(params.offset)).all()
    return Page(
        items=invoice_svc.list_items(db, [(i, name) for i, name in rows]),
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


def _invoice_action(action: str) -> Callable[..., InvoiceOut]:
    fn = {"issue": invoice_svc.issue, "mark-paid": invoice_svc.mark_paid, "void": invoice_svc.void}[
        action
    ]

    def handler(
        invoice_id: uuid.UUID, request: Request, admin: AdminUser, db: DbSession
    ) -> InvoiceOut:
        invoice = invoice_svc.get_invoice(db, invoice_id, lock=True)
        fn(db, admin, invoice, client_ip(request))
        db.commit()
        return invoice_svc.invoice_out(db, invoice)

    return handler


for _action in ("issue", "mark-paid", "void"):
    router.add_api_route(
        f"/invoices/{{invoice_id}}/{_action}",
        _invoice_action(_action),
        methods=["POST"],
        response_model=InvoiceOut,
        name=f"invoice_{_action.replace('-', '_')}",
    )
