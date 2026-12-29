"""Launch Campaigns API: planning and running campaigns (brands, agencies, the NextBanyan team) and
offers, drafts, posts and payments (pages)."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select

from app.api.deps import (
    AdminUser,
    CurrentUser,
    DbSession,
    InfluencerUser,
    OwnerOrAdmin,
    client_ip,
)
from app.core import storage
from app.core.config import get_settings
from app.core.errors import AppError, forbidden, not_found
from app.core.rate_limit import limiter
from app.models import InfluencerProfile, LaunchBooking, LaunchCampaign, PageGroup
from app.models.enums import BookingStatus, LaunchStatus, Role
from app.schemas.common import Page, PageParams, page_params
from app.schemas.launch import (
    BonusDecisionIn,
    BookingDetail,
    BookingOut,
    CancelIn,
    ConversionsIn,
    DeclineIn,
    DisputeIn,
    InviteIn,
    InviteResult,
    LaunchCampaignIn,
    LaunchCampaignListItem,
    LaunchCampaignOut,
    LaunchCampaignUpdate,
    LaunchEarnings,
    LaunchIn,
    LaunchMatchOut,
    LaunchPayoutIn,
    LaunchPayoutOut,
    LaunchReport,
    LaunchTemplatesOut,
    LedgerIn,
    LedgerOut,
    LineAdd,
    LineUpdate,
    MetricsConfirmIn,
    PageGroupIn,
    PageGroupOut,
    PublishIn,
    RecommendationOut,
    RecommendIn,
    ResolveIn,
    ReviewIn,
)
from app.services import (
    access,
    audit,
    launch_matching,
    launch_planning,
    launch_reports,
    platform_settings,
)
from app.services import launch_bookings as bookings
from app.services import launch_campaigns as svc

router = APIRouter(prefix="/launch", tags=["launch"])

# ---- planning --------------------------------------------------------------------------------


@router.get("/templates", response_model=LaunchTemplatesOut)
@limiter.limit("60/minute")
def templates(request: Request, db: DbSession) -> LaunchTemplatesOut:
    """Industry playbooks, wave templates and page types. Public: the pricing calculator uses it."""
    return launch_planning.templates_out(db)


@router.post("/recommend", response_model=RecommendationOut)
def recommend(body: RecommendIn, user: OwnerOrAdmin, db: DbSession) -> RecommendationOut:
    fee_bps = platform_settings.get(db, "launch_fee_bps")
    return launch_planning.recommend(db, body, fee_bps)


# ---- campaigns -------------------------------------------------------------------------------


@router.post("/campaigns", response_model=LaunchCampaignOut, status_code=status.HTTP_201_CREATED)
def create_campaign(
    body: LaunchCampaignIn, request: Request, user: OwnerOrAdmin, db: DbSession
) -> LaunchCampaignOut:
    campaign = svc.create(db, user, body, client_ip(request))
    db.commit()
    return svc.campaign_out(db, campaign)


@router.get("/campaigns", response_model=Page[LaunchCampaignListItem])
def list_campaigns(
    user: OwnerOrAdmin,
    db: DbSession,
    params: PageParams = Depends(page_params),
    status: LaunchStatus | None = None,
    business_id: uuid.UUID | None = None,
    q: str | None = Query(None, max_length=100),
) -> Page[LaunchCampaignListItem]:
    items, total = svc.list_campaigns(db, user, params, status, business_id, q)
    return Page(items=items, total=total, page=params.page, page_size=params.page_size)


@router.get("/campaigns/{campaign_id}", response_model=LaunchCampaignOut)
def get_campaign(campaign_id: uuid.UUID, user: OwnerOrAdmin, db: DbSession) -> LaunchCampaignOut:
    return svc.campaign_out(db, access.launch_campaign_for(db, user, campaign_id))


@router.put("/campaigns/{campaign_id}", response_model=LaunchCampaignOut)
def replace_draft(
    campaign_id: uuid.UUID,
    body: LaunchCampaignIn,
    request: Request,
    user: OwnerOrAdmin,
    db: DbSession,
) -> LaunchCampaignOut:
    campaign = access.launch_campaign_for(db, user, campaign_id, lock=True)
    svc.replace_draft(db, campaign, body, user, client_ip(request))
    db.commit()
    return svc.campaign_out(db, campaign)


@router.patch("/campaigns/{campaign_id}", response_model=LaunchCampaignOut)
def update_campaign(
    campaign_id: uuid.UUID,
    body: LaunchCampaignUpdate,
    request: Request,
    user: OwnerOrAdmin,
    db: DbSession,
) -> LaunchCampaignOut:
    campaign = access.launch_campaign_for(db, user, campaign_id, lock=True)
    svc.update(db, campaign, body, user, client_ip(request))
    db.commit()
    return svc.campaign_out(db, campaign)


@router.post("/campaigns/{campaign_id}/launch", response_model=LaunchCampaignOut)
def launch_campaign(
    campaign_id: uuid.UUID, body: LaunchIn, request: Request, user: OwnerOrAdmin, db: DbSession
) -> LaunchCampaignOut:
    campaign = access.launch_campaign_for(db, user, campaign_id, lock=True)
    svc.launch(db, campaign, user, client_ip(request))
    db.commit()
    return svc.campaign_out(db, campaign)


@router.post("/campaigns/{campaign_id}/complete", response_model=LaunchCampaignOut)
def complete_campaign(
    campaign_id: uuid.UUID, request: Request, user: OwnerOrAdmin, db: DbSession
) -> LaunchCampaignOut:
    campaign = access.launch_campaign_for(db, user, campaign_id, lock=True)
    svc.complete(db, campaign, user, client_ip(request))
    db.commit()
    return svc.campaign_out(db, campaign)


@router.post("/campaigns/{campaign_id}/cancel", response_model=LaunchCampaignOut)
def cancel_campaign(
    campaign_id: uuid.UUID, request: Request, user: OwnerOrAdmin, db: DbSession
) -> LaunchCampaignOut:
    campaign = access.launch_campaign_for(db, user, campaign_id, lock=True)
    svc.cancel(db, campaign, user, client_ip(request))
    db.commit()
    return svc.campaign_out(db, campaign)


@router.post("/campaigns/{campaign_id}/lines", response_model=LaunchCampaignOut)
def add_line(
    campaign_id: uuid.UUID, body: LineAdd, request: Request, user: OwnerOrAdmin, db: DbSession
) -> LaunchCampaignOut:
    campaign = access.launch_campaign_for(db, user, campaign_id, lock=True)
    svc.add_line(db, campaign, body, user, client_ip(request))
    db.commit()
    return svc.campaign_out(db, campaign)


@router.patch("/campaigns/{campaign_id}/lines/{line_id}", response_model=LaunchCampaignOut)
def update_line(
    campaign_id: uuid.UUID,
    line_id: uuid.UUID,
    body: LineUpdate,
    request: Request,
    user: OwnerOrAdmin,
    db: DbSession,
) -> LaunchCampaignOut:
    campaign = access.launch_campaign_for(db, user, campaign_id, lock=True)
    line = svc.line_for(db, campaign, line_id)
    svc.update_line(db, line, body.pages_needed, user, client_ip(request))
    db.commit()
    db.refresh(campaign)
    return svc.campaign_out(db, campaign)


@router.get("/campaigns/{campaign_id}/lines/{line_id}/matches", response_model=list[LaunchMatchOut])
def line_matches(
    campaign_id: uuid.UUID,
    line_id: uuid.UUID,
    user: OwnerOrAdmin,
    db: DbSession,
    include_booked: bool = True,
) -> list[LaunchMatchOut]:
    campaign = access.launch_campaign_for(db, user, campaign_id)
    line = svc.line_for(db, campaign, line_id)
    return launch_matching.rank(db, campaign, line, include_booked=include_booked, limit=100)


@router.post("/campaigns/{campaign_id}/lines/{line_id}/invites", response_model=InviteResult)
def invite_pages(
    campaign_id: uuid.UUID,
    line_id: uuid.UUID,
    body: InviteIn,
    user: OwnerOrAdmin,
    db: DbSession,
) -> InviteResult:
    campaign = access.launch_campaign_for(db, user, campaign_id, lock=True)
    line = svc.line_for(db, campaign, line_id)
    if body.group_id is not None:
        group = access.page_group_for(db, user, body.group_id)
        result = bookings.invite_group(db, campaign, line, group, user)
    else:
        result = bookings.invite(db, campaign, line, body.influencer_ids, user)
    db.commit()
    return result


@router.post("/campaigns/{campaign_id}/lines/{line_id}/fill", response_model=InviteResult)
def fill_line(
    campaign_id: uuid.UUID, line_id: uuid.UUID, user: OwnerOrAdmin, db: DbSession
) -> InviteResult:
    """Offer the line's open slots to the best-matching pages that haven't been asked yet."""
    campaign = access.launch_campaign_for(db, user, campaign_id, lock=True)
    line = svc.line_for(db, campaign, line_id)
    if campaign.status != LaunchStatus.active:
        raise AppError(409, "campaign_not_active", "Launch the campaign first.")
    sent = bookings.fill_line(db, campaign, line, user)
    db.commit()
    return InviteResult(invited=sent, skipped=[], open_slots=bookings.open_slots(db, line))


@router.get("/campaigns/{campaign_id}/bookings", response_model=list[BookingOut])
def campaign_bookings(
    campaign_id: uuid.UUID,
    user: OwnerOrAdmin,
    db: DbSession,
    status: BookingStatus | None = None,
    wave_id: uuid.UUID | None = None,
) -> list[BookingOut]:
    campaign = access.launch_campaign_for(db, user, campaign_id)
    stmt = select(LaunchBooking).where(LaunchBooking.campaign_id == campaign.id)
    if status is not None:
        stmt = stmt.where(LaunchBooking.status == status)
    if wave_id is not None:
        stmt = stmt.where(LaunchBooking.wave_id == wave_id)
    rows = list(db.scalars(stmt.order_by(LaunchBooking.created_at)))
    return bookings.bookings_out(db, rows, user)


@router.get("/campaigns/{campaign_id}/report", response_model=LaunchReport)
def campaign_report(campaign_id: uuid.UUID, user: OwnerOrAdmin, db: DbSession) -> LaunchReport:
    """Published and pending posts, views, clicks, conversions, cost per result, best pages."""
    return launch_reports.campaign_report(db, access.launch_campaign_for(db, user, campaign_id))


@router.get("/campaigns/{campaign_id}/ledger", response_model=list[LedgerOut])
def campaign_ledger(campaign_id: uuid.UUID, user: OwnerOrAdmin, db: DbSession) -> list[LedgerOut]:
    return svc.ledger_out(db, access.launch_campaign_for(db, user, campaign_id))


@router.post(
    "/campaigns/{campaign_id}/ledger",
    response_model=LedgerOut,
    status_code=status.HTTP_201_CREATED,
)
def record_ledger(
    campaign_id: uuid.UUID, body: LedgerIn, request: Request, admin: AdminUser, db: DbSession
) -> LedgerOut:
    campaign = access.launch_campaign_for(db, admin, campaign_id, lock=True)
    entry = svc.add_ledger_entry(db, campaign, body, admin, client_ip(request))
    db.commit()
    return next(e for e in svc.ledger_out(db, campaign) if e.id == entry.id)


# ---- saved page groups -----------------------------------------------------------------------


def _group_out(db: DbSession, group: PageGroup) -> PageGroupOut:
    pages = db.scalars(
        select(InfluencerProfile).where(InfluencerProfile.id.in_(group.influencer_ids))
    ).all()
    order = {pid: i for i, pid in enumerate(group.influencer_ids)}
    return PageGroupOut(
        id=group.id,
        business_id=group.business_id,
        name=group.name,
        pages=[bookings.page_brief(p) for p in sorted(pages, key=lambda p: order[p.id])],
        created_at=group.created_at,
    )


@router.get("/groups", response_model=list[PageGroupOut])
def list_groups(
    user: OwnerOrAdmin, db: DbSession, business_id: uuid.UUID | None = None
) -> list[PageGroupOut]:
    business = access.resolve_business(db, user, business_id)
    groups = db.scalars(
        select(PageGroup).where(PageGroup.business_id == business.id).order_by(PageGroup.name)
    ).all()
    return [_group_out(db, g) for g in groups]


@router.post("/groups", response_model=PageGroupOut, status_code=status.HTTP_201_CREATED)
def create_group(
    body: PageGroupIn, request: Request, user: OwnerOrAdmin, db: DbSession
) -> PageGroupOut:
    business = access.resolve_business(db, user, body.business_id)
    ids = list(dict.fromkeys(body.influencer_ids))
    found = set(db.scalars(select(InfluencerProfile.id).where(InfluencerProfile.id.in_(ids))))
    if found != set(ids):
        raise AppError(422, "validation_error", "Some of those pages don't exist.")
    if db.scalar(
        select(PageGroup.id).where(
            PageGroup.business_id == business.id, PageGroup.name == body.name
        )
    ):
        raise AppError(409, "group_exists", "You already have a group with that name.")
    group = PageGroup(
        business_id=business.id, name=body.name, influencer_ids=ids, created_by_user_id=user.id
    )
    db.add(group)
    db.flush()
    audit.record(
        db,
        actor_id=user.id,
        action="page_group.created",
        entity_type="page_group",
        entity_id=group.id,
        data={"name": group.name, "pages": len(ids)},
        ip=client_ip(request),
    )
    db.commit()
    return _group_out(db, group)


@router.delete("/groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_group(group_id: uuid.UUID, request: Request, user: OwnerOrAdmin, db: DbSession) -> None:
    group = access.page_group_for(db, user, group_id)
    audit.record(
        db,
        actor_id=user.id,
        action="page_group.deleted",
        entity_type="page_group",
        entity_id=group.id,
        data={"name": group.name, "pages": len(group.influencer_ids)},
        ip=client_ip(request),
    )
    db.delete(group)
    db.commit()


# ---- bookings --------------------------------------------------------------------------------

BOOKING_VIEWS: dict[str, set[BookingStatus]] = {
    "offers": {BookingStatus.offered},
    "active": {
        BookingStatus.accepted,
        BookingStatus.submitted,
        BookingStatus.changes_requested,
        BookingStatus.approved,
        BookingStatus.published,
        BookingStatus.verified,
    },
    "done": {
        BookingStatus.completed,
        BookingStatus.declined,
        BookingStatus.expired,
        BookingStatus.withdrawn,
        BookingStatus.cancelled,
    },
}


@router.get("/bookings", response_model=Page[BookingOut])
def list_bookings(
    user: CurrentUser,
    db: DbSession,
    params: PageParams = Depends(page_params),
    view: Literal["offers", "active", "done"] | None = None,
    status: BookingStatus | None = None,
    business_id: uuid.UUID | None = None,
    influencer_id: uuid.UUID | None = None,
    q: str | None = Query(None, max_length=100),
) -> Page[BookingOut]:
    """A page's own offers and bookings; admins see everyone's. Brands see theirs in each
    campaign."""
    stmt = select(LaunchBooking)
    if user.role == Role.influencer:
        profile = access.my_influencer_profile(db, user)
        stmt = stmt.where(LaunchBooking.influencer_id == profile.id)
    elif user.role != Role.admin:
        raise forbidden("Open the campaign to see its bookings.")
    if q and (words := q.strip().lstrip("@")):
        stmt = stmt.where(
            or_(
                LaunchBooking.influencer.has(
                    InfluencerProfile.handle.icontains(words, autoescape=True)
                ),
                LaunchBooking.campaign.has(LaunchCampaign.title.icontains(words, autoescape=True)),
            )
        )
    if status is not None:
        stmt = stmt.where(LaunchBooking.status == status)
    if business_id is not None:
        stmt = stmt.where(LaunchBooking.campaign.has(LaunchCampaign.business_id == business_id))
    if influencer_id is not None:
        stmt = stmt.where(LaunchBooking.influencer_id == influencer_id)
    if view is not None:
        stmt = stmt.where(LaunchBooking.status.in_(BOOKING_VIEWS[view]))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = list(
        db.scalars(
            stmt.order_by(LaunchBooking.updated_at.desc())
            .limit(params.page_size)
            .offset(params.offset)
        )
    )
    return Page(
        items=bookings.bookings_out(db, rows, user),
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


@router.get("/earnings", response_model=LaunchEarnings)
def my_earnings(user: InfluencerUser, db: DbSession) -> LaunchEarnings:
    """A page's Launch Campaign earnings: earned, paid, still owed and upcoming."""
    return launch_reports.page_earnings(db, access.my_influencer_profile(db, user).id)


@router.get("/bookings/{booking_id}", response_model=BookingDetail)
def get_booking(booking_id: uuid.UUID, user: CurrentUser, db: DbSession) -> BookingDetail:
    return bookings.booking_detail(db, access.booking_for(db, user, booking_id), user)


def _detail(db: DbSession, booking: LaunchBooking, user: CurrentUser) -> BookingDetail:
    db.commit()
    db.refresh(booking)
    return bookings.booking_detail(db, booking, user)


@router.post("/bookings/{booking_id}/accept", response_model=BookingDetail)
def accept(
    booking_id: uuid.UUID, request: Request, user: InfluencerUser, db: DbSession
) -> BookingDetail:
    booking = access.booking_for(db, user, booking_id, lock=True)
    bookings.accept(db, booking, user, client_ip(request))
    return _detail(db, booking, user)


@router.post("/bookings/{booking_id}/decline", response_model=BookingDetail)
def decline(
    booking_id: uuid.UUID, body: DeclineIn, request: Request, user: InfluencerUser, db: DbSession
) -> BookingDetail:
    booking = access.booking_for(db, user, booking_id, lock=True)
    bookings.decline(db, booking, user, client_ip(request), body.reason)
    return _detail(db, booking, user)


@router.post("/bookings/{booking_id}/withdraw", response_model=BookingDetail)
def withdraw(
    booking_id: uuid.UUID, request: Request, user: OwnerOrAdmin, db: DbSession
) -> BookingDetail:
    booking = access.booking_for(db, user, booking_id, lock=True)
    bookings.withdraw(db, booking, user, client_ip(request))
    return _detail(db, booking, user)


@router.post("/bookings/{booking_id}/submissions", response_model=BookingDetail)
def submit_draft(
    booking_id: uuid.UUID,
    user: InfluencerUser,
    db: DbSession,
    caption: Annotated[str, Form(max_length=2200)] = "",
    media_link: Annotated[str | None, Form(max_length=500)] = None,
    files: Annotated[list[UploadFile] | None, File()] = None,
    design_id: Annotated[uuid.UUID | None, Form()] = None,
    confirm_rights: Annotated[bool, Form()] = False,
) -> BookingDetail:
    """A page's draft post (its own images, a link, or a designer's approved design), or a
    designer's finished design."""
    booking = access.booking_for(db, user, booking_id, lock=True)
    limit = get_settings().max_upload_bytes
    few = (files or [])[: bookings.MAX_DRAFT_IMAGES + 1]
    images = [f.file.read(limit + 1) for f in few if f.filename]
    link = (media_link or "").strip() or None
    if link and not link.lower().startswith("https://"):
        raise AppError(422, "validation_error", "Draft links must start with https://")
    bookings.submit_draft(
        db,
        booking,
        user,
        caption=caption,
        images=images,
        media_link=link,
        design_id=design_id,
        confirm_rights=confirm_rights,
    )
    return _detail(db, booking, user)


def _private_file(path: str) -> FileResponse:
    resolved = storage.resolve(path)
    return FileResponse(
        resolved,
        media_type=storage.MEDIA_TYPES.get(resolved.suffix.lstrip("."), "application/octet-stream"),
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": "inline",
        },
    )


@router.get("/submissions/{submission_id}/media/{index}")
def submission_media(
    submission_id: uuid.UUID, index: int, user: CurrentUser, db: DbSession
) -> FileResponse:
    submission = access.submission_for(db, user, submission_id)
    if not 0 <= index < len(submission.media_paths):
        raise not_found("Image")
    return _private_file(submission.media_paths[index])


@router.post("/bookings/{booking_id}/review", response_model=BookingDetail)
def review(
    booking_id: uuid.UUID, body: ReviewIn, request: Request, user: OwnerOrAdmin, db: DbSession
) -> BookingDetail:
    booking = access.booking_for(db, user, booking_id, lock=True)
    bookings.review_draft(db, booking, user, body.decision, body.feedback, client_ip(request))
    return _detail(db, booking, user)


@router.post("/bookings/{booking_id}/publish", response_model=BookingDetail)
def publish(
    booking_id: uuid.UUID, body: PublishIn, request: Request, user: InfluencerUser, db: DbSession
) -> BookingDetail:
    booking = access.booking_for(db, user, booking_id, lock=True)
    bookings.publish(db, booking, user, body.post_url, client_ip(request))
    return _detail(db, booking, user)


@router.post("/bookings/{booking_id}/verify", response_model=BookingDetail)
def verify(
    booking_id: uuid.UUID, request: Request, admin: AdminUser, db: DbSession
) -> BookingDetail:
    booking = access.booking_for(db, admin, booking_id, lock=True)
    bookings.verify_delivery(db, booking, admin, client_ip(request))
    return _detail(db, booking, admin)


@router.post("/bookings/{booking_id}/metrics", response_model=BookingDetail)
def submit_metrics(
    booking_id: uuid.UUID,
    user: InfluencerUser,
    db: DbSession,
    file: Annotated[UploadFile, File()],
    views: Annotated[int | None, Form(ge=0, le=2_000_000_000)] = None,
    reach: Annotated[int | None, Form(ge=0, le=2_000_000_000)] = None,
    shares: Annotated[int | None, Form(ge=0, le=2_000_000_000)] = None,
    likes: Annotated[int | None, Form(ge=0, le=2_000_000_000)] = None,
) -> BookingDetail:
    booking = access.booking_for(db, user, booking_id, lock=True)
    data = file.file.read(get_settings().max_upload_bytes + 1)
    bookings.submit_metrics(
        db, booking, user, views=views, reach=reach, shares=shares, likes=likes, screenshot=data
    )
    return _detail(db, booking, user)


@router.get("/bookings/{booking_id}/insights")
def insights(booking_id: uuid.UUID, user: CurrentUser, db: DbSession) -> FileResponse:
    booking = access.booking_for(db, user, booking_id)
    if not booking.insights_path:
        raise not_found("Screenshot")
    return _private_file(booking.insights_path)


@router.post("/bookings/{booking_id}/metrics/confirm", response_model=BookingDetail)
def confirm_metrics(
    booking_id: uuid.UUID,
    body: MetricsConfirmIn,
    request: Request,
    admin: AdminUser,
    db: DbSession,
) -> BookingDetail:
    booking = access.booking_for(db, admin, booking_id, lock=True)
    bookings.confirm_metrics(db, booking, admin, body, client_ip(request))
    return _detail(db, booking, admin)


@router.post("/bookings/{booking_id}/conversions", response_model=BookingDetail)
def record_conversions(
    booking_id: uuid.UUID,
    body: ConversionsIn,
    request: Request,
    user: OwnerOrAdmin,
    db: DbSession,
) -> BookingDetail:
    booking = access.booking_for(db, user, booking_id, lock=True)
    bookings.record_conversions(db, booking, user, body.conversions, client_ip(request))
    return _detail(db, booking, user)


@router.post("/bookings/{booking_id}/bonus", response_model=BookingDetail)
def decide_bonus(
    booking_id: uuid.UUID,
    body: BonusDecisionIn,
    request: Request,
    admin: AdminUser,
    db: DbSession,
) -> BookingDetail:
    booking = access.booking_for(db, admin, booking_id, lock=True)
    bookings.decide_bonus(db, booking, admin, body.earned, body.note, client_ip(request))
    return _detail(db, booking, admin)


@router.post("/bookings/{booking_id}/cancel", response_model=BookingDetail)
def cancel_booking(
    booking_id: uuid.UUID, body: CancelIn, request: Request, admin: AdminUser, db: DbSession
) -> BookingDetail:
    booking = access.booking_for(db, admin, booking_id, lock=True)
    bookings.cancel(db, booking, admin, body.reason, client_ip(request))
    return _detail(db, booking, admin)


@router.post("/bookings/{booking_id}/dispute", response_model=BookingDetail)
def raise_dispute(
    booking_id: uuid.UUID, body: DisputeIn, request: Request, user: CurrentUser, db: DbSession
) -> BookingDetail:
    booking = access.booking_for(db, user, booking_id, lock=True)
    bookings.raise_dispute(db, booking, user, body.reason, client_ip(request))
    return _detail(db, booking, user)


@router.post("/bookings/{booking_id}/dispute/resolve", response_model=BookingDetail)
def resolve_dispute(
    booking_id: uuid.UUID, body: ResolveIn, request: Request, admin: AdminUser, db: DbSession
) -> BookingDetail:
    booking = access.booking_for(db, admin, booking_id, lock=True)
    bookings.resolve_dispute(
        db, booking, admin, body.resolution, body.cancel_booking, client_ip(request)
    )
    return _detail(db, booking, admin)


@router.post(
    "/bookings/{booking_id}/payouts",
    response_model=LaunchPayoutOut,
    status_code=status.HTTP_201_CREATED,
)
def record_payout(
    booking_id: uuid.UUID,
    body: LaunchPayoutIn,
    request: Request,
    admin: AdminUser,
    db: DbSession,
) -> LaunchPayoutOut:
    booking = access.booking_for(db, admin, booking_id, lock=True)
    payout = bookings.record_payout(db, booking, admin, body, client_ip(request))
    db.commit()
    return bookings.payout_out(payout)


@router.post("/payouts/{payout_id}/confirm", response_model=LaunchPayoutOut)
def confirm_payout(payout_id: uuid.UUID, user: InfluencerUser, db: DbSession) -> LaunchPayoutOut:
    payout = access.launch_payout_for(db, user, payout_id)
    bookings.confirm_payout(db, payout, user)
    db.commit()
    return bookings.payout_out(payout)
