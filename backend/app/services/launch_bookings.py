"""Launch Campaign bookings: one page in one wave, from offer to payment (LocalPulse brief §6).

    offered ──accept──▶ accepted ──draft──▶ submitted ──approve──▶ approved ──post link──▶ published
       │                    ▲                  │ changes                                    │
       │                    └──────────────────┘                      NextBanyan verifies ──┘
       ├─ decline / expire: the next best page gets the offer                    ▼
       └─ withdraw (brand)                                    verified ──bonus decided──▶ completed

A page that accepted but doesn't deliver is `cancelled` (by the NextBanyan team, or when the
campaign is cancelled before the post went live). Offers are fixed: there is no haggling with 80
pages.

Meme designers take the same steps up to `submitted`, but the brand's approval is the delivery: an
approved design goes straight to `completed`, its fee falls due, and the pages booked in that wave
can use it in their drafts. Designs are due when the wave opens and earn no bonus.

Every step notifies the other side and writes an audit row. Base fees are due 48 hours after
delivery is verified; bonuses 48 hours after they are earned. NextBanyan pays the pages and records
it.
"""

import re
import uuid
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import clock, storage
from app.core.errors import AppError, conflict, forbidden
from app.models import (
    AuditLog,
    InfluencerProfile,
    LaunchBooking,
    LaunchCampaign,
    LaunchLine,
    LaunchPayout,
    LaunchSubmission,
    LaunchWave,
    PageGroup,
    User,
)
from app.models.enums import (
    BOOKING_DELIVERED,
    BOOKING_IN_PROGRESS,
    BOOKING_LIVE,
    AccountType,
    BonusMetric,
    BonusStatus,
    BookingStatus,
    LaunchStatus,
    PayoutKind,
    Platform,
    Role,
    SubmissionStatus,
)
from app.schemas.launch import (
    BookingCampaignBrief,
    BookingDetail,
    BookingOut,
    BookingWaveBrief,
    DesignOut,
    DisputeOut,
    InviteResult,
    LaunchPayoutIn,
    LaunchPayoutOut,
    MetricsConfirmIn,
    MetricsOut,
    PageBrief,
    SkippedPage,
    SubmissionOut,
    TimelineEntry,
)
from app.services import access, audit, launch_matching, launch_tracking, notifications
from app.services.launch_fees import rupees
from app.services.launch_planning import DESIGN_PAYMENT_TERMS, PAYMENT_TERMS
from app.services.launch_templates import (
    AD_DISCLOSURE_RULE,
    DESIGN_DELIVERABLES,
    DESIGN_RIGHTS_RULE,
    TEMPLATES,
    bonus_condition,
)

OFFER_MIN_LEAD = timedelta(hours=2)  # no new offers this close to a wave's window closing
DESIGN_MIN_LEAD = timedelta(hours=12)  # nor to designers this close to it opening
EARLY_POST_GRACE = timedelta(hours=1)
BASE_PAYOUT_SLA = timedelta(hours=48)
BONUS_PAYOUT_SLA = timedelta(hours=48)
CONVERSION_REPORTING_GRACE = timedelta(hours=72)  # time the brand has to report results
MAX_DRAFT_IMAGES = 4
DISCLOSURE_WINDOW = 125  # characters Instagram shows before "… more"
DISCLOSURE_RE = re.compile(
    r"(?<![\w#])#?(ad|ads|advertisement|sponsored|collaboration|collab|partnership|"
    r"paidpartnership)(?!\w)",
    re.IGNORECASE,
)
POST_URL_RE = {
    Platform.instagram: re.compile(
        r"^https://(www\.)?instagram\.com/(p|reel|reels|tv|stories)/[^\s]+$", re.IGNORECASE
    ),
    Platform.youtube: re.compile(
        r"^https://((www|m)\.)?(youtube\.com/(watch\?|shorts/)|youtu\.be/)[^\s]+$", re.IGNORECASE
    ),
}
ANY_HTTPS = re.compile(r"^https://[^\s]+$", re.IGNORECASE)

Side = Literal["page", "brand", "double"]


# ---- helpers ---------------------------------------------------------------------------------


def when(dt: datetime) -> str:
    """13 Dec, 9:30 am (India time), matching how the app shows times."""
    local = clock.to_ist(dt)
    hour = local.hour % 12 or 12
    return f"{local.day} {local:%b}, {hour}:{local:%M} {'am' if local.hour < 12 else 'pm'}"


def side_of(user: User, booking: LaunchBooking) -> Side:
    if user.role == Role.admin:
        return "double"
    if user.role == Role.influencer and booking.influencer.user_id == user.id:
        return "page"
    if user.role == Role.business_owner and booking.campaign.business.owner_user_id == user.id:
        return "brand"
    raise forbidden("This booking isn't yours.")


def brand_recipients(campaign: LaunchCampaign) -> set[uuid.UUID]:
    return {campaign.business.owner_user_id, campaign.created_by_user_id}


def _require(booking: LaunchBooking, statuses: set[BookingStatus], what: str) -> None:
    if booking.status not in statuses:
        label = booking.status.value.replace("_", " ")
        raise AppError(409, "invalid_transition", f"You can't {what} a booking that is {label}.")


def _require_running(campaign: LaunchCampaign) -> None:
    if campaign.status != LaunchStatus.active:
        raise AppError(409, "campaign_not_active", "This campaign isn't running.")


def _audit(
    db: Session,
    booking: LaunchBooking,
    actor: User | None,
    action: str,
    ip: str | None = None,
    **data: object,
) -> None:
    audit.record(
        db,
        actor_id=actor.id if actor else None,
        action=f"launch_booking.{action}",
        entity_type="launch_booking",
        entity_id=booking.id,
        data={"status": booking.status.value, **data},
        ip=ip,
    )


def brand_link(db: Session, user_id: uuid.UUID, path: str) -> str:
    """Admins running a managed campaign open it under /admin; brand owners under /app."""
    user = db.get(User, user_id)
    prefix = "/admin/launch" if user is not None and user.role == Role.admin else "/app/launch"
    return f"{prefix}{path}"


def _notify_brand(
    db: Session, booking: LaunchBooking, type_: str, title: str, body: str = ""
) -> None:
    for uid in brand_recipients(booking.campaign):
        link = brand_link(db, uid, f"/bookings/{booking.id}")
        notifications.notify(db, uid, type_, title, body, link)


def _notify_page(
    db: Session, booking: LaunchBooking, type_: str, title: str, body: str = ""
) -> None:
    notifications.notify(
        db, booking.influencer.user_id, type_, title, body, f"/app/offers/{booking.id}"
    )


def _notify_double(
    db: Session, booking: LaunchBooking, type_: str, title: str, body: str = ""
) -> None:
    notifications.notify_admins(db, type_, title, body, f"/admin/launch/bookings/{booking.id}")


def _terms(booking: LaunchBooking) -> str:
    terms = rupees(booking.base_paise)
    if booking.bonus_paise:
        terms += f" + {rupees(booking.bonus_paise)} bonus"
    return terms


def has_disclosure(caption: str) -> bool:
    """An ASCI-style ad label (#ad, Sponsored, Paid partnership…) near the start of the caption."""
    match = DISCLOSURE_RE.search(caption or "")
    return match is not None and match.start() < DISCLOSURE_WINDOW


def offer_deadline(campaign: LaunchCampaign, line: LaunchLine, now: datetime) -> datetime | None:
    """When a new offer on this line would expire; None when it's too late to offer."""
    if line.is_design:
        latest = line.wave.publish_from - DESIGN_MIN_LEAD
    else:
        latest = line.wave.publish_until - OFFER_MIN_LEAD
    if latest <= now:
        return None
    return min(now + timedelta(hours=campaign.offer_expiry_hours), latest)


def live_count(db: Session, line: LaunchLine) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(LaunchBooking)
            .where(LaunchBooking.line_id == line.id, LaunchBooking.status.in_(BOOKING_LIVE))
        )
        or 0
    )


def open_slots(db: Session, line: LaunchLine) -> int:
    return max(0, line.pages_needed - live_count(db, line))


# ---- offers ----------------------------------------------------------------------------------


def _make_offer(
    db: Session,
    campaign: LaunchCampaign,
    line: LaunchLine,
    page: InfluencerProfile,
    *,
    source: str,
    match_score: float | None,
    deadline: datetime,
    actor: User | None,
) -> LaunchBooking:
    booking = LaunchBooking(
        campaign_id=campaign.id,
        line_id=line.id,
        wave_id=line.wave_id,
        influencer_id=page.id,
        status=BookingStatus.offered,
        base_paise=line.base_paise,
        bonus_paise=line.bonus_paise,
        source=source,
        match_score=match_score,
        offer_expires_at=deadline,
    )
    db.add(booking)
    db.flush()
    db.refresh(booking)
    condition = bonus_condition(
        campaign.bonus_metric,
        campaign.bonus_threshold,
        campaign.bonus_window_hours,
        campaign.result_label,
    )
    _notify_page(
        db,
        booking,
        "launch_offer",
        f"New offer from {campaign.business.name}: {_terms(booking)}",
        f"{campaign.title} · {line.wave.name}"
        + (f". One design by {when(line.wave.publish_from)}." if line.is_design else "")
        + (f". Bonus for {condition}." if condition and booking.bonus_paise else "")
        + f" Reply by {when(deadline)}.",
    )
    _audit(db, booking, actor, "offered", source=source, base_paise=booking.base_paise)
    return booking


def fill_line(
    db: Session,
    campaign: LaunchCampaign,
    line: LaunchLine,
    actor: User | None = None,
    *,
    source: str = "match",
) -> int:
    """Send offers to the best-matching pages until every slot on the line is taken or offered.

    `source` is "replacement" when a slot reopened because a page declined, let the offer expire
    or was cancelled.
    """
    if campaign.status != LaunchStatus.active:
        return 0
    deadline = offer_deadline(campaign, line, clock.now())
    slots = open_slots(db, line)
    if deadline is None or slots <= 0:
        return 0
    sent = 0
    for match in launch_matching.rank(db, campaign, line, limit=slots):
        page = db.get(InfluencerProfile, match.influencer_id)
        assert page is not None
        _make_offer(
            db,
            campaign,
            line,
            page,
            source=source,
            match_score=match.score,
            deadline=deadline,
            actor=actor,
        )
        sent += 1
    return sent


def fill_campaign(db: Session, campaign: LaunchCampaign, actor: User | None = None) -> int:
    lines = sorted(campaign.lines, key=lambda line: (line.wave.position, line.created_at))
    return sum(fill_line(db, campaign, line, actor) for line in lines)


def invite(
    db: Session,
    campaign: LaunchCampaign,
    line: LaunchLine,
    page_ids: list[uuid.UUID],
    actor: User,
    *,
    source: str = "hand_picked",
) -> InviteResult:
    """Offer this line to specific pages (hand-picked, or a saved group), best first."""
    _require_running(campaign)
    deadline = offer_deadline(campaign, line, clock.now())
    if deadline is None:
        raise AppError(409, "wave_closed", f"It's too late to send offers for {line.wave.name}.")
    booked = set(
        db.scalars(select(LaunchBooking.influencer_id).where(LaunchBooking.wave_id == line.wave_id))
    )
    slots = open_slots(db, line)
    invited = 0
    skipped: list[SkippedPage] = []
    for page_id in dict.fromkeys(page_ids):
        page = db.get(InfluencerProfile, page_id)
        if page is None:
            skipped.append(SkippedPage(influencer_id=page_id, handle=None, reason="Not found."))
            continue
        reason = launch_matching.ineligibility_reason(db, campaign, line, page)
        if reason is None and page.id in booked:
            reason = "Already asked for this wave."
        if reason is None and slots <= 0:
            reason = "No open slots left on this line."
        if reason is not None:
            skipped.append(SkippedPage(influencer_id=page.id, handle=page.handle, reason=reason))
            continue
        _make_offer(
            db,
            campaign,
            line,
            page,
            source=source,
            match_score=None,
            deadline=deadline,
            actor=actor,
        )
        booked.add(page.id)
        slots -= 1
        invited += 1
    return InviteResult(invited=invited, skipped=skipped, open_slots=slots)


def invite_group(
    db: Session, campaign: LaunchCampaign, line: LaunchLine, group: PageGroup, actor: User
) -> InviteResult:
    if group.business_id != campaign.business_id:
        raise forbidden("That saved group belongs to another business.")
    return invite(db, campaign, line, list(group.influencer_ids), actor, source="saved_group")


def accept(db: Session, booking: LaunchBooking, actor: User, ip: str | None) -> LaunchBooking:
    if side_of(actor, booking) != "page":
        raise forbidden("Only the page can accept this offer.")
    _require(booking, {BookingStatus.offered}, "accept")
    _require_running(booking.campaign)
    now = clock.now()
    if booking.offer_expires_at <= now:
        raise AppError(409, "offer_expired", "This offer has expired.")
    booking.status = BookingStatus.accepted
    booking.responded_at = now
    if not booking.is_design:
        booking.tracking_code = launch_tracking.new_tracking_code(db)
    _notify_brand(
        db,
        booking,
        "launch_accepted",
        f"@{booking.influencer.handle} accepted: {booking.campaign.title}",
        f"{booking.wave.name} · {_terms(booking)}. Their "
        f"{'design' if booking.is_design else 'draft'} comes to you for approval.",
    )
    _audit(db, booking, actor, "accepted", ip)
    return booking


def decline(
    db: Session, booking: LaunchBooking, actor: User, ip: str | None, reason: str | None = None
) -> LaunchBooking:
    if side_of(actor, booking) != "page":
        raise forbidden("Only the page can decline this offer.")
    _require(booking, {BookingStatus.offered}, "decline")
    booking.status = BookingStatus.declined
    booking.responded_at = clock.now()
    booking.decline_reason = reason
    _notify_brand(
        db,
        booking,
        "launch_declined",
        f"@{booking.influencer.handle} declined: {booking.campaign.title}",
        f"NextBanyan is offering the slot to the next best "
        f"{'designer' if booking.is_design else 'page'}." + (f" “{reason}”" if reason else ""),
    )
    _audit(db, booking, actor, "declined", ip, reason=reason)
    db.flush()
    fill_line(db, booking.campaign, booking.line, actor, source="replacement")
    return booking


def withdraw(db: Session, booking: LaunchBooking, actor: User, ip: str | None) -> LaunchBooking:
    if side_of(actor, booking) == "page":
        raise forbidden("Only the brand can withdraw an offer.")
    _require(booking, {BookingStatus.offered}, "withdraw")
    booking.status = BookingStatus.withdrawn
    booking.responded_at = clock.now()
    _notify_page(
        db, booking, "launch_withdrawn", f"{booking.campaign.business.name} withdrew an offer"
    )
    _audit(db, booking, actor, "withdrawn", ip)
    return booking


def expire_offers(db: Session, now: datetime | None = None) -> int:
    """Hourly: offers past their deadline expire, and their slots go to the next best pages."""
    now = now or clock.now()
    overdue = (
        LaunchBooking.status == BookingStatus.offered,
        LaunchBooking.offer_expires_at <= now,
    )
    expired = 0
    for campaign_id in db.scalars(select(LaunchBooking.campaign_id).where(*overdue).distinct()):
        # Same lock order as the API: the campaign, then its bookings (services/access.py).
        campaign = db.scalar(
            select(LaunchCampaign)
            .where(LaunchCampaign.id == campaign_id)
            .with_for_update(of=LaunchCampaign, key_share=True)
            .execution_options(populate_existing=True)
        )
        if campaign is None:
            continue
        due = db.scalars(
            select(LaunchBooking)
            .where(LaunchBooking.campaign_id == campaign_id, *overdue)
            .order_by(LaunchBooking.offer_expires_at)
            .with_for_update(of=LaunchBooking, key_share=True)
            .execution_options(populate_existing=True)
        ).all()
        for booking in due:
            booking.status = BookingStatus.expired
            _notify_page(
                db,
                booking,
                "launch_expired",
                f"An offer from {campaign.business.name} expired",
                campaign.title,
            )
            _audit(db, booking, None, "expired")
        db.flush()
        for line_id in dict.fromkeys(b.line_id for b in due):
            line = db.get(LaunchLine, line_id)
            if line is not None:
                fill_line(db, campaign, line, source="replacement")
        expired += len(due)
    return expired


# ---- content and publishing ------------------------------------------------------------------


def _check_post_draft(caption: str, *, has_media: bool) -> None:
    if not caption:
        raise AppError(422, "validation_error", "Add the caption you'll post.")
    if not has_disclosure(caption):
        raise AppError(
            422,
            "missing_disclosure",
            "Label the post as an ad near the start of the caption, for example #ad or "
            "Paid partnership, so people see it before “more”.",
        )
    if not has_media:
        raise AppError(422, "validation_error", "Upload the meme or add a link to your draft.")


def _check_design(images: list[bytes], confirm_rights: bool) -> None:
    if not images:
        raise AppError(422, "validation_error", "Upload the finished design.")
    if not confirm_rights:
        raise AppError(
            422,
            "rights_not_confirmed",
            "Confirm the design is your own work and that the brand and its pages may post it.",
        )


def _approved_designs(db: Session, booking: LaunchBooking) -> list[LaunchSubmission]:
    """Approved designs made for the wave this page posts in, newest first."""
    return list(
        db.scalars(
            select(LaunchSubmission)
            .join(LaunchBooking, LaunchBooking.id == LaunchSubmission.booking_id)
            .join(LaunchLine, LaunchLine.id == LaunchBooking.line_id)
            .where(
                LaunchBooking.wave_id == booking.wave_id,
                LaunchBooking.status.in_(BOOKING_DELIVERED),
                LaunchLine.account_type == AccountType.designer,
                LaunchSubmission.status == SubmissionStatus.approved,
            )
            .order_by(LaunchSubmission.reviewed_at.desc())
        )
    )


def _approved_design(db: Session, booking: LaunchBooking, design_id: uuid.UUID) -> LaunchSubmission:
    for design in _approved_designs(db, booking):
        if design.id == design_id:
            return design
    raise AppError(422, "validation_error", "Choose one of the designs approved for this wave.")


def submit_draft(
    db: Session,
    booking: LaunchBooking,
    actor: User,
    *,
    caption: str,
    images: list[bytes],
    media_link: str | None,
    design_id: uuid.UUID | None = None,
    confirm_rights: bool = False,
) -> LaunchSubmission:
    if side_of(actor, booking) != "page":
        raise forbidden("Only the page can send a draft.")
    _require(booking, {BookingStatus.accepted, BookingStatus.changes_requested}, "send a draft for")
    _require_running(booking.campaign)
    caption = (caption or "").strip()
    if len(caption) > 2200:
        raise AppError(422, "validation_error", "Instagram captions can be up to 2,200 characters.")
    if len(images) > MAX_DRAFT_IMAGES:
        raise AppError(422, "validation_error", f"Upload up to {MAX_DRAFT_IMAGES} images.")
    if booking.is_design:
        _check_design(images, confirm_rights)
        design_id = media_link = None
    else:
        _check_post_draft(caption, has_media=bool(images or media_link or design_id))
    if design_id is not None:
        # The approved files themselves, so what's posted is what the brand approved.
        paths = list(_approved_design(db, booking, design_id).media_paths)
    else:
        paths = [storage.save_image(data, f"launch/{booking.id}") for data in images]
    version = (
        db.scalar(
            select(func.max(LaunchSubmission.version)).where(
                LaunchSubmission.booking_id == booking.id
            )
        )
        or 0
    ) + 1
    submission = LaunchSubmission(
        booking_id=booking.id,
        version=version,
        caption=caption,
        media_paths=paths,
        media_link=media_link,
        design_id=design_id,
        status=SubmissionStatus.pending,
    )
    db.add(submission)
    booking.status = BookingStatus.submitted
    _notify_brand(
        db,
        booking,
        "launch_draft",
        f"@{booking.influencer.handle} sent a {'design' if booking.is_design else 'draft'}",
        f"{booking.campaign.title} · {booking.wave.name}. Approve it or ask for changes.",
    )
    if booking.campaign.is_managed:
        _notify_double(
            db, booking, "launch_draft", f"Draft to review: @{booking.influencer.handle}"
        )
    _audit(db, booking, actor, "draft_submitted", version=version)
    db.flush()
    return submission


def latest_submission(db: Session, booking: LaunchBooking) -> LaunchSubmission | None:
    return db.scalar(
        select(LaunchSubmission)
        .where(LaunchSubmission.booking_id == booking.id)
        .order_by(LaunchSubmission.version.desc())
        .limit(1)
    )


def review_draft(
    db: Session,
    booking: LaunchBooking,
    actor: User,
    decision: Literal["approve", "changes"],
    feedback: str | None,
    ip: str | None,
) -> LaunchBooking:
    if side_of(actor, booking) == "page":
        raise forbidden("The brand reviews drafts.")
    _require(booking, {BookingStatus.submitted}, "review")
    submission = latest_submission(db, booking)
    assert submission is not None
    now = clock.now()
    submission.reviewed_by_user_id = actor.id
    submission.reviewed_at = now
    submission.feedback = feedback
    wave = booking.wave
    if decision == "approve" and booking.is_design:
        submission.status = SubmissionStatus.approved
        _deliver_design(db, booking, now)
    elif decision == "approve":
        submission.status = SubmissionStatus.approved
        booking.status = BookingStatus.approved
        _notify_page(
            db,
            booking,
            "launch_approved",
            f"Draft approved: {booking.campaign.title}",
            f"Post between {when(wave.publish_from)} and "
            f"{when(wave.publish_until)}, with your tracking link, "
            "then add the post link on NextBanyan.",
        )
    else:
        submission.status = SubmissionStatus.changes_requested
        booking.status = BookingStatus.changes_requested
        _notify_page(
            db,
            booking,
            "launch_changes",
            f"Changes requested: {booking.campaign.title}",
            feedback or "",
        )
    _audit(db, booking, actor, f"draft_{submission.status.value}", ip, version=submission.version)
    return booking


def _deliver_design(db: Session, booking: LaunchBooking, now: datetime) -> None:
    """The brand approved the design: it's delivered, the fee is due, and pages can use it."""
    booking.delivery_verified_at = now
    booking.payout_due_at = now + BASE_PAYOUT_SLA
    booking.status = BookingStatus.verified
    _complete_if_settled(booking, now)
    _notify_page(
        db,
        booking,
        "launch_approved",
        f"Design approved: {booking.campaign.title}",
        f"Your fee of {rupees(booking.base_paise)} will be paid by {when(booking.payout_due_at)}.",
    )
    waiting = db.scalars(
        select(LaunchBooking)
        .join(LaunchLine, LaunchLine.id == LaunchBooking.line_id)
        .where(
            LaunchBooking.wave_id == booking.wave_id,
            LaunchBooking.status.in_([BookingStatus.accepted, BookingStatus.changes_requested]),
            LaunchLine.account_type != AccountType.designer,
        )
    )
    for page_booking in waiting:
        _notify_page(
            db,
            page_booking,
            "launch_design_ready",
            f"A design is ready to use: {booking.campaign.title}",
            f"Made by @{booking.influencer.handle}. You can send it as your draft.",
        )


def _valid_post_url(page: InfluencerProfile, url: str) -> bool:
    pattern = POST_URL_RE.get(page.platform, ANY_HTTPS)
    return bool(pattern.match(url.strip()))


def publish(
    db: Session, booking: LaunchBooking, actor: User, post_url: str, ip: str | None
) -> LaunchBooking:
    if side_of(actor, booking) != "page":
        raise forbidden("Only the page adds its post link.")
    _require(booking, {BookingStatus.approved}, "add a post link to")
    url = post_url.strip()
    if not _valid_post_url(booking.influencer, url):
        where = {
            Platform.instagram: "an instagram.com post, reel or story link",
            Platform.youtube: "a YouTube link",
        }.get(booking.influencer.platform, "a full https:// link")
        raise AppError(422, "validation_error", f"Paste {where}.")
    now = clock.now()
    wave = booking.wave
    if now < wave.publish_from - EARLY_POST_GRACE:
        raise AppError(
            409,
            "window_not_open",
            f"Your posting window opens {when(wave.publish_from)}. "
            "Posting early can break the brand's launch plan.",
        )
    booking.post_url = url
    booking.published_at = now
    booking.status = BookingStatus.published
    if now > wave.publish_until and "late_post" not in booking.flag_reasons:
        booking.flag_reasons = [*booking.flag_reasons, "late_post"]
    _notify_double(
        db,
        booking,
        "launch_published",
        f"Check @{booking.influencer.handle}'s post",
        f"{booking.campaign.title} · {wave.name}",
    )
    _notify_brand(
        db,
        booking,
        "launch_published",
        f"@{booking.influencer.handle} posted",
        "NextBanyan checks the post is live and labelled as an ad.",
    )
    _audit(db, booking, actor, "published", ip, post_url=url)
    return booking


def _complete_if_settled(booking: LaunchBooking, now: datetime) -> None:
    no_bonus = booking.bonus_paise == 0 or booking.campaign.bonus_metric == BonusMetric.none
    if booking.status == BookingStatus.verified and (
        no_bonus or booking.bonus_status in (BonusStatus.earned, BonusStatus.missed)
    ):
        booking.status = BookingStatus.completed
        booking.completed_at = now


def verify_delivery(
    db: Session, booking: LaunchBooking, actor: User, ip: str | None
) -> LaunchBooking:
    if actor.role != Role.admin:
        raise forbidden("The NextBanyan team verifies posts.")
    _require(booking, {BookingStatus.published}, "verify")
    now = clock.now()
    booking.status = BookingStatus.verified
    booking.delivery_verified_at = now
    booking.payout_due_at = now + BASE_PAYOUT_SLA
    if booking.bonus_paise and booking.campaign.bonus_metric != BonusMetric.none:
        booking.bonus_status = booking.bonus_status or BonusStatus.pending
        evaluate_bonus(db, booking, now)
    _complete_if_settled(booking, now)
    _notify_page(
        db,
        booking,
        "launch_verified",
        f"Post verified: {booking.campaign.title}",
        f"Your base fee of {rupees(booking.base_paise)} will be paid by "
        f"{when(booking.payout_due_at)}.",
    )
    _notify_brand(
        db, booking, "launch_verified", f"@{booking.influencer.handle}'s post is verified"
    )
    _audit(db, booking, actor, "delivery_verified", ip)
    return booking


def cancel(
    db: Session, booking: LaunchBooking, actor: User, reason: str, ip: str | None
) -> LaunchBooking:
    """The page accepted but isn't delivering. No payment; the slot is offered again."""
    if actor.role != Role.admin:
        raise forbidden("The NextBanyan team cancels bookings.")
    _require(booking, set(BOOKING_IN_PROGRESS), "cancel")
    booking.status = BookingStatus.cancelled
    booking.cancel_reason = reason
    _notify_page(
        db, booking, "launch_cancelled", f"Booking cancelled: {booking.campaign.title}", reason
    )
    _notify_brand(
        db,
        booking,
        "launch_cancelled",
        f"@{booking.influencer.handle}'s booking was cancelled",
        "NextBanyan is offering the slot to another page."
        if booking.campaign.status == LaunchStatus.active
        else reason,
    )
    _audit(db, booking, actor, "cancelled", ip, reason=reason)
    db.flush()
    fill_line(db, booking.campaign, booking.line, actor, source="replacement")
    return booking


# ---- results, bonuses and payment ------------------------------------------------------------


def _require_post(booking: LaunchBooking) -> None:
    if booking.is_design:
        raise conflict("Designs don't have a post of their own.", code="is_design")


def submit_metrics(
    db: Session,
    booking: LaunchBooking,
    actor: User,
    *,
    views: int | None,
    reach: int | None,
    shares: int | None,
    likes: int | None,
    screenshot: bytes,
) -> LaunchBooking:
    if side_of(actor, booking) != "page":
        raise forbidden("Only the page sends its post insights.")
    _require_post(booking)
    _require(
        booking,
        {BookingStatus.published, BookingStatus.verified, BookingStatus.completed},
        "send insights for",
    )
    if booking.metrics_confirmed_at is not None:
        raise conflict("NextBanyan already confirmed these numbers.", code="metrics_confirmed")
    path = storage.save_image(screenshot, f"launch/{booking.id}/insights")
    old = booking.insights_path
    booking.insights_path = path
    booking.views, booking.reach, booking.shares, booking.likes = views, reach, shares, likes
    booking.metrics_submitted_at = clock.now()
    outlier = (reach is not None and reach > 3 * max(booking.influencer.follower_count, 1)) or (
        shares is not None and reach is not None and reach > 0 and shares > reach // 2
    )
    if outlier and "metrics_outlier" not in booking.flag_reasons:
        booking.flag_reasons = [*booking.flag_reasons, "metrics_outlier"]
    _notify_double(
        db, booking, "launch_metrics", f"Insights to confirm: @{booking.influencer.handle}"
    )
    _audit(
        db,
        booking,
        actor,
        "metrics_submitted",
        views=views,
        reach=reach,
        shares=shares,
        likes=likes,
    )
    db.flush()
    storage.delete(old)
    return booking


def confirm_metrics(
    db: Session, booking: LaunchBooking, actor: User, data: MetricsConfirmIn, ip: str | None
) -> LaunchBooking:
    if actor.role != Role.admin:
        raise forbidden("The NextBanyan team confirms insights.")
    if booking.metrics_submitted_at is None:
        raise conflict("The page hasn't sent its insights yet.", code="no_metrics")
    for field in ("views", "reach", "shares", "likes"):
        value = getattr(data, field)
        if value is not None:
            setattr(booking, field, value)
    booking.metrics_confirmed_at = clock.now()
    booking.metrics_from_instagram = False  # tomorrow's reading leaves what they confirmed alone
    _audit(
        db,
        booking,
        actor,
        "metrics_confirmed",
        ip,
        views=booking.views,
        reach=booking.reach,
        shares=booking.shares,
        likes=booking.likes,
    )
    return booking


def record_instagram_numbers(
    db: Session, booking: LaunchBooking, media_id: str, numbers: dict[str, int], now: datetime
) -> None:
    """Straight from Instagram, so nobody has to send or confirm them."""
    access.lock_row(db, booking)
    if booking.metrics_confirmed_at is not None and not booking.metrics_from_instagram:
        return  # our team confirmed them by hand
    first = not booking.metrics_from_instagram
    booking.instagram_media_id = media_id
    booking.metrics_from_instagram = True
    for field in ("views", "reach", "shares", "likes"):
        if field in numbers:
            setattr(booking, field, numbers[field])
    booking.metrics_submitted_at = booking.metrics_submitted_at or now
    booking.metrics_confirmed_at = now
    if first:  # without the numbers: they can ask us to delete those, and this log stays
        _audit(db, booking, None, "metrics_from_instagram")


def erase_instagram_numbers(db: Session, influencer_id: uuid.UUID) -> None:
    """The person asked for the data we read from Instagram to be deleted."""
    for booking in db.scalars(
        select(LaunchBooking).where(
            LaunchBooking.influencer_id == influencer_id,
            LaunchBooking.metrics_from_instagram.is_(True),
        )
    ):
        booking.views = booking.reach = booking.shares = booking.likes = None
        booking.metrics_submitted_at = booking.metrics_confirmed_at = None
        booking.metrics_from_instagram, booking.instagram_media_id = False, None


def record_conversions(
    db: Session, booking: LaunchBooking, actor: User, conversions: int, ip: str | None
) -> LaunchBooking:
    if side_of(actor, booking) == "page":
        raise forbidden("The brand confirms results.")
    _require_post(booking)
    if booking.campaign.bonus_metric != BonusMetric.conversions:
        raise conflict("This campaign's bonus isn't based on confirmed results.")
    _require(
        booking,
        {BookingStatus.published, BookingStatus.verified, BookingStatus.completed},
        "record results for",
    )
    previous = booking.conversions
    booking.conversions = conversions
    _audit(
        db, booking, actor, "conversions_recorded", ip, previous=previous, conversions=conversions
    )
    evaluate_bonus(db, booking, clock.now())
    _complete_if_settled(booking, clock.now())
    return booking


def _settle_bonus(db: Session, booking: LaunchBooking, status: BonusStatus, now: datetime) -> None:
    booking.bonus_status = status
    booking.bonus_decided_at = now
    if status == BonusStatus.earned:
        booking.bonus_due_at = now + BONUS_PAYOUT_SLA
        _notify_page(
            db,
            booking,
            "launch_bonus",
            f"Bonus earned: {rupees(booking.bonus_paise)}",
            f"{booking.campaign.title}. NextBanyan pays it by {when(booking.bonus_due_at)}.",
        )
    elif status == BonusStatus.missed:
        _notify_page(
            db,
            booking,
            "launch_bonus_missed",
            f"Bonus not reached: {booking.campaign.title}",
            "Your base fee is unaffected.",
        )
    _audit(db, booking, None, f"bonus_{status.value}")


def evaluate_bonus(db: Session, booking: LaunchBooking, now: datetime) -> bool:
    """Decide a pending bonus once its results are in. Returns True when it was decided."""
    campaign = booking.campaign
    if (
        booking.bonus_status != BonusStatus.pending
        or booking.status not in BOOKING_DELIVERED
        or booking.published_at is None
        or not campaign.bonus_threshold
    ):
        return False
    window_end = booking.published_at + timedelta(hours=campaign.bonus_window_hours)
    if campaign.bonus_metric == BonusMetric.link_clicks:
        if now < window_end:
            return False
        clicks = launch_tracking.valid_clicks_between(db, booking, booking.published_at, window_end)
        if clicks < campaign.bonus_threshold:
            _settle_bonus(db, booking, BonusStatus.missed, now)
            return True
        flags = launch_tracking.click_flags(db, booking, booking.published_at, window_end)
        if flags:
            booking.flag_reasons = sorted(set(booking.flag_reasons) | set(flags))
            booking.bonus_status = BonusStatus.held
            _notify_double(
                db,
                booking,
                "launch_bonus_held",
                f"Unusual clicks on @{booking.influencer.handle}'s link",
                ", ".join(flags).replace("_", " "),
            )
            _audit(db, booking, None, "bonus_held", flags=flags)
            return False
        _settle_bonus(db, booking, BonusStatus.earned, now)
        return True
    if campaign.bonus_metric == BonusMetric.conversions:
        if (booking.conversions or 0) >= campaign.bonus_threshold:
            _settle_bonus(db, booking, BonusStatus.earned, now)
            return True
        if now >= window_end + CONVERSION_REPORTING_GRACE:
            _settle_bonus(db, booking, BonusStatus.missed, now)
            return True
    return False


def decide_bonus(
    db: Session, booking: LaunchBooking, actor: User, earned: bool, note: str | None, ip: str | None
) -> LaunchBooking:
    """The NextBanyan team settles a held (or still pending) bonus by hand."""
    if actor.role != Role.admin:
        raise forbidden("The NextBanyan team decides held bonuses.")
    if booking.status not in BOOKING_DELIVERED or booking.bonus_status not in (
        BonusStatus.held,
        BonusStatus.pending,
    ):
        raise conflict("There's no bonus waiting for a decision on this booking.")
    now = clock.now()
    _settle_bonus(db, booking, BonusStatus.earned if earned else BonusStatus.missed, now)
    _complete_if_settled(booking, now)
    _audit(db, booking, actor, "bonus_decided", ip, earned=earned, note=note)
    return booking


def settle_due_bonuses(db: Session, now: datetime | None = None) -> int:
    """Hourly: decide bonuses whose results window has closed."""
    now = now or clock.now()
    decided = 0
    pending = db.scalars(
        select(LaunchBooking)
        .where(
            LaunchBooking.bonus_status == BonusStatus.pending,
            LaunchBooking.status.in_(BOOKING_DELIVERED),
        )
        # Someone acting on a booking right now goes first; the next run picks it up.
        .with_for_update(of=LaunchBooking, key_share=True, skip_locked=True)
    ).all()
    for booking in pending:
        if evaluate_bonus(db, booking, now):
            _complete_if_settled(booking, now)
            decided += 1
    db.flush()
    return decided


def send_window_reminders(db: Session, now: datetime | None = None) -> int:
    """Hourly: tell approved pages their posting window has opened (once)."""
    now = now or clock.now()
    due = db.scalars(
        select(LaunchBooking)
        .join(LaunchWave, LaunchWave.id == LaunchBooking.wave_id)
        .where(
            LaunchBooking.status == BookingStatus.approved,
            LaunchBooking.reminded_at.is_(None),
            LaunchWave.publish_from <= now,
            LaunchWave.publish_until > now,
        )
        .with_for_update(of=LaunchBooking, key_share=True, skip_locked=True)
    ).all()
    for booking in due:
        booking.reminded_at = now
        _notify_page(
            db,
            booking,
            "launch_window_open",
            f"Time to post: {booking.campaign.title}",
            f"Your window closes {when(booking.wave.publish_until)}. "
            "Use your tracking link and label the post as an ad.",
        )
    db.flush()
    return len(due)


def record_payout(
    db: Session, booking: LaunchBooking, actor: User, data: LaunchPayoutIn, ip: str | None
) -> LaunchPayout:
    if actor.role != Role.admin:
        raise forbidden("The NextBanyan team records payments to pages.")
    if data.kind == PayoutKind.base:
        if booking.status not in BOOKING_DELIVERED:
            raise conflict("Pay the base fee once delivery is verified.", code="not_payable")
        due = booking.base_paise
    else:
        if booking.bonus_status != BonusStatus.earned:
            raise conflict("This page hasn't earned its bonus.", code="not_payable")
        due = booking.bonus_paise
    if data.amount_paise > due:
        raise AppError(422, "validation_error", f"That's more than the {rupees(due)} owed.")
    payout = LaunchPayout(
        booking_id=booking.id,
        kind=data.kind,
        amount_paise=data.amount_paise,
        reference=data.reference,
        paid_at=data.paid_at or clock.now(),
        recorded_by_user_id=actor.id,
        note=data.note,
    )
    db.add(payout)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise conflict(
            f"The {data.kind.value} fee for this booking is already recorded.", code="already_paid"
        ) from exc
    _notify_page(
        db,
        booking,
        "launch_paid",
        f"NextBanyan paid you {rupees(payout.amount_paise)}",
        f"{booking.campaign.title} · {data.kind.value} fee · ref {payout.reference}. "
        "Confirm it arrived.",
    )
    _audit(
        db,
        booking,
        actor,
        f"{data.kind.value}_paid",
        ip,
        amount_paise=payout.amount_paise,
        reference=payout.reference,
    )
    return payout


def confirm_payout(db: Session, payout: LaunchPayout, actor: User) -> LaunchPayout:
    booking = db.get(LaunchBooking, payout.booking_id)
    assert booking is not None
    if side_of(actor, booking) != "page":
        raise forbidden("Only the page confirms a payment arrived.")
    if payout.confirmed_at is None:
        payout.confirmed_at = clock.now()
        _audit(db, booking, actor, "payment_confirmed", kind=payout.kind.value)
    return payout


# ---- disputes --------------------------------------------------------------------------------


def raise_dispute(
    db: Session, booking: LaunchBooking, actor: User, reason: str, ip: str | None
) -> LaunchBooking:
    side = side_of(actor, booking)
    if booking.status in (BookingStatus.offered, BookingStatus.declined, BookingStatus.expired):
        raise conflict("Disputes are for bookings a page accepted.")
    if booking.disputed_at is not None and booking.dispute_resolved_at is None:
        raise conflict("This booking already has an open dispute.", code="dispute_open")
    booking.disputed_at = clock.now()
    booking.dispute_reason = reason
    booking.dispute_raised_by_user_id = actor.id
    booking.dispute_resolved_at = None
    booking.dispute_resolution = None
    _notify_double(
        db, booking, "launch_dispute", f"Dispute on @{booking.influencer.handle}'s booking", reason
    )
    if side == "page":
        _notify_brand(
            db, booking, "launch_dispute", f"@{booking.influencer.handle} raised a dispute", reason
        )
    elif side == "brand":
        _notify_page(
            db,
            booking,
            "launch_dispute",
            f"{booking.campaign.business.name} raised a dispute",
            reason,
        )
    _audit(db, booking, actor, "dispute_raised", ip, side=side, reason=reason)
    return booking


def resolve_dispute(
    db: Session,
    booking: LaunchBooking,
    actor: User,
    resolution: str,
    cancel_booking: bool,
    ip: str | None,
) -> LaunchBooking:
    if actor.role != Role.admin:
        raise forbidden("The NextBanyan team resolves disputes.")
    if booking.disputed_at is None or booking.dispute_resolved_at is not None:
        raise conflict("There's no open dispute on this booking.")
    booking.dispute_resolved_at = clock.now()
    booking.dispute_resolution = resolution
    _audit(db, booking, actor, "dispute_resolved", ip, resolution=resolution, cancel=cancel_booking)
    if cancel_booking:
        cancel(db, booking, actor, resolution, ip)
    else:
        _notify_page(db, booking, "launch_dispute_resolved", "Dispute resolved", resolution)
        _notify_brand(db, booking, "launch_dispute_resolved", "Dispute resolved", resolution)
    return booking


# ---- campaign-wide ---------------------------------------------------------------------------


def close_for_campaign(
    db: Session, campaign: LaunchCampaign, actor: User | None, *, cancelling: bool
) -> None:
    """Withdraw open offers; when cancelling, also cancel bookings whose post isn't live yet."""
    bookings = db.scalars(
        select(LaunchBooking).where(LaunchBooking.campaign_id == campaign.id)
    ).all()
    for booking in bookings:
        if booking.status == BookingStatus.offered:
            booking.status = BookingStatus.withdrawn
            booking.responded_at = clock.now()
            _notify_page(
                db,
                booking,
                "launch_withdrawn",
                f"{campaign.business.name} closed an offer",
                campaign.title,
            )
            _audit(db, booking, actor, "withdrawn_with_campaign")
        elif cancelling and booking.status in (
            BookingStatus.accepted,
            BookingStatus.submitted,
            BookingStatus.changes_requested,
            BookingStatus.approved,
        ):
            booking.status = BookingStatus.cancelled
            booking.cancel_reason = (
                "The campaign was cancelled before your design was approved."
                if booking.is_design
                else "The campaign was cancelled before your post went live."
            )
            _notify_page(
                db,
                booking,
                "launch_cancelled",
                f"Campaign cancelled: {campaign.title}",
                booking.cancel_reason,
            )
            _audit(db, booking, actor, "cancelled_with_campaign")


# ---- serialisation ---------------------------------------------------------------------------


def awaiting(
    booking: LaunchBooking, paid: set[PayoutKind], viewer: Side = "brand"
) -> tuple[Side | None, str | None]:
    """Whose move it is, and the next step phrased for whoever is looking."""
    s = booking.status
    page = f"@{booking.influencer.handle}"
    window = f"{when(booking.wave.publish_from)} and {when(booking.wave.publish_until)}"
    if s == BookingStatus.offered:
        deadline = when(booking.offer_expires_at)
        if viewer == "page":
            return "page", f"Accept or decline by {deadline}."
        return "page", f"Waiting for {page} to reply (by {deadline})."
    work = "design" if booking.is_design else "draft"
    if s in (BookingStatus.accepted, BookingStatus.changes_requested):
        by = f" by {when(booking.wave.publish_from)}" if booking.is_design else ""
        if viewer == "page":
            return "page", f"Send your {work} for approval{by}."
        return "page", f"Waiting for {page}'s {work}{by}."
    if s == BookingStatus.submitted:
        reviewer: Side = "double" if booking.campaign.is_managed else "brand"
        if viewer == "page":
            return reviewer, f"Waiting for the brand to review your {work}."
        return reviewer, f"Review the {work}."
    if s == BookingStatus.approved:
        if viewer == "page":
            return "page", f"Post between {window}, then add the post link."
        return "page", f"{page} posts between {window}."
    if s == BookingStatus.published:
        if viewer == "double":
            return "double", "Check the post is live, matches the draft and is labelled as an ad."
        return "double", "NextBanyan is checking the post is live and labelled as an ad."
    if s in BOOKING_DELIVERED:
        if PayoutKind.base not in paid:
            due = f" by {when(booking.payout_due_at)}" if booking.payout_due_at else ""
            fee = "fee" if booking.is_design else "base fee"
            text = {
                "page": f"NextBanyan pays your {fee}{due}.",
                "brand": f"NextBanyan pays {page}'s {fee}{due}.",
                "double": f"Pay the {fee}{due}.",
            }[viewer]
            return "double", text
        if booking.bonus_status == BonusStatus.earned and PayoutKind.bonus not in paid:
            return (
                "double",
                "Pay the bonus." if viewer == "double" else "NextBanyan pays the bonus.",
            )
        if booking.bonus_status == BonusStatus.held:
            return "double", "NextBanyan is checking the clicks before deciding the bonus."
        if booking.bonus_status == BonusStatus.pending:
            if booking.campaign.bonus_metric == BonusMetric.conversions:
                if viewer == "page":
                    return "brand", "Waiting for the brand to confirm the results from your post."
                return "brand", "Confirm how many results this post brought."
            return None, "Counting link clicks until the bonus window closes."
    return None, None


def _campaign_brief(campaign: LaunchCampaign, *, is_design: bool) -> BookingCampaignBrief:
    template = TEMPLATES[campaign.industry]
    return BookingCampaignBrief(
        id=campaign.id,
        title=campaign.title,
        business_name=campaign.business.name,
        industry=campaign.industry,
        brief=campaign.brief,
        deliverables=DESIGN_DELIVERABLES if is_design else campaign.deliverables,
        dos_and_donts=campaign.dos_and_donts,
        guidelines=[*template.guidelines, DESIGN_RIGHTS_RULE if is_design else AD_DISCLOSURE_RULE],
        bonus_metric=campaign.bonus_metric,
        bonus_condition=bonus_condition(
            campaign.bonus_metric,
            campaign.bonus_threshold,
            campaign.bonus_window_hours,
            campaign.result_label,
        ),
        bonus_window_hours=campaign.bonus_window_hours,
        launch_date=campaign.launch_date,
        status=campaign.status,
        is_managed=campaign.is_managed,
    )


def page_brief(page: InfluencerProfile) -> PageBrief:
    return PageBrief(
        id=page.id,
        handle=page.handle,
        display_name=page.display_name,
        account_type=page.account_type,
        follower_count=page.follower_count,
        avatar_url=page.avatar_url,
        profile_url=page.profile_url,
    )


def _payouts(db: Session, booking_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[LaunchPayout]]:
    out: dict[uuid.UUID, list[LaunchPayout]] = {i: [] for i in booking_ids}
    if booking_ids:
        for p in db.scalars(
            select(LaunchPayout)
            .where(LaunchPayout.booking_id.in_(booking_ids))
            .order_by(LaunchPayout.paid_at)
        ):
            out[p.booking_id].append(p)
    return out


def booking_out(
    booking: LaunchBooking,
    *,
    clicks: int,
    payouts: list[LaunchPayout],
    viewer: User,
    dispute_side: Side | None = None,
) -> BookingOut:
    paid = {p.kind for p in payouts}
    viewer_side: Side = (
        "double"
        if viewer.role == Role.admin
        else "page"
        if viewer.role == Role.influencer
        else "brand"
    )
    who, step = awaiting(booking, paid, viewer_side)
    dispute = None
    if booking.disputed_at is not None:
        dispute = DisputeOut(
            raised_at=booking.disputed_at,
            reason=booking.dispute_reason or "",
            raised_by=dispute_side or "double",
            resolved_at=booking.dispute_resolved_at,
            resolution=booking.dispute_resolution,
        )
    show_link = booking.status not in (
        BookingStatus.offered,
        BookingStatus.declined,
        BookingStatus.expired,
        BookingStatus.withdrawn,
    )
    return BookingOut(
        id=booking.id,
        is_design=booking.is_design,
        status=booking.status,
        source=booking.source,
        match_score=booking.match_score if viewer.role != Role.influencer else None,
        base_paise=booking.base_paise,
        bonus_paise=booking.bonus_paise,
        max_earnings_paise=booking.base_paise + booking.bonus_paise,
        campaign=_campaign_brief(booking.campaign, is_design=booking.is_design),
        wave=BookingWaveBrief(
            id=booking.wave.id,
            name=booking.wave.name,
            brief=booking.wave.brief,
            publish_from=booking.wave.publish_from,
            publish_until=booking.wave.publish_until,
        ),
        line_id=booking.line_id,
        account_type=booking.line.account_type,
        page=page_brief(booking.influencer),
        offered_at=booking.created_at,
        offer_expires_at=booking.offer_expires_at,
        design_due_at=booking.wave.publish_from if booking.is_design else None,
        responded_at=booking.responded_at,
        decline_reason=booking.decline_reason,
        tracking_url=launch_tracking.tracking_url(booking) if show_link else None,
        post_url=booking.post_url,
        published_at=booking.published_at,
        delivery_verified_at=booking.delivery_verified_at,
        payout_due_at=booking.payout_due_at,
        bonus_due_at=booking.bonus_due_at,
        metrics=MetricsOut(
            views=booking.views,
            reach=booking.reach,
            shares=booking.shares,
            likes=booking.likes,
            submitted_at=booking.metrics_submitted_at,
            confirmed_at=booking.metrics_confirmed_at,
            from_instagram=booking.metrics_from_instagram,
            has_screenshot=booking.insights_path is not None,
        ),
        conversions=booking.conversions,
        valid_clicks=clicks,
        bonus_status=booking.bonus_status,
        bonus_decided_at=booking.bonus_decided_at,
        flag_reasons=list(booking.flag_reasons) if viewer.role == Role.admin else [],
        cancel_reason=booking.cancel_reason,
        completed_at=booking.completed_at,
        dispute=dispute,
        base_paid_paise=sum(p.amount_paise for p in payouts if p.kind == PayoutKind.base),
        bonus_paid_paise=sum(p.amount_paise for p in payouts if p.kind == PayoutKind.bonus),
        payment_terms=DESIGN_PAYMENT_TERMS if booking.is_design else PAYMENT_TERMS,
        awaiting=who,
        next_step=step,
        updated_at=booking.updated_at,
    )


def _dispute_side(db: Session, booking: LaunchBooking) -> Side | None:
    if booking.dispute_raised_by_user_id is None:
        return None
    raiser = db.get(User, booking.dispute_raised_by_user_id)
    if raiser is None:
        return None
    if raiser.role == Role.admin:
        return "double"
    return "page" if raiser.role == Role.influencer else "brand"


def bookings_out(db: Session, bookings: list[LaunchBooking], viewer: User) -> list[BookingOut]:
    ids = [b.id for b in bookings]
    clicks = launch_tracking.valid_click_counts(db, ids)
    payouts = _payouts(db, ids)
    return [
        booking_out(
            b,
            clicks=clicks.get(b.id, 0),
            payouts=payouts[b.id],
            viewer=viewer,
            dispute_side=_dispute_side(db, b),
        )
        for b in bookings
    ]


def payout_out(p: LaunchPayout) -> LaunchPayoutOut:
    return LaunchPayoutOut(
        id=p.id,
        booking_id=p.booking_id,
        kind=p.kind,
        amount_paise=p.amount_paise,
        reference=p.reference,
        paid_at=p.paid_at,
        confirmed_at=p.confirmed_at,
        note=p.note,
    )


TIMELINE_TEXT = {
    "offered": "Offer sent",
    "accepted": "Offer accepted",
    "declined": "Offer declined",
    "withdrawn": "Offer withdrawn",
    "withdrawn_with_campaign": "Offer closed with the campaign",
    "expired": "Offer expired",
    "draft_submitted": "Draft sent",
    "draft_approved": "Draft approved",
    "draft_changes_requested": "Changes requested",
    "published": "Post link added",
    "delivery_verified": "Post verified",
    "metrics_submitted": "Insights sent",
    "metrics_confirmed": "Insights confirmed",
    "metrics_from_instagram": "Results read from Instagram",
    "conversions_recorded": "Results recorded",
    "bonus_earned": "Bonus earned",
    "bonus_missed": "Bonus not reached",
    "bonus_held": "Bonus held for review",
    "bonus_decided": "Bonus decided by NextBanyan",
    "base_paid": "Base fee paid",
    "bonus_paid": "Bonus paid",
    "payment_confirmed": "Payment confirmed by the page",
    "cancelled": "Booking cancelled",
    "cancelled_with_campaign": "Cancelled with the campaign",
    "dispute_raised": "Dispute raised",
    "dispute_resolved": "Dispute resolved",
}
DESIGN_TIMELINE_TEXT = {
    "draft_submitted": "Design sent",
    "draft_approved": "Design approved",
    "base_paid": "Fee paid",
}


def _designer_handle(db: Session, submission: LaunchSubmission) -> str | None:
    if submission.design_id is None:
        return None
    return db.scalar(
        select(InfluencerProfile.handle)
        .join(LaunchBooking, LaunchBooking.influencer_id == InfluencerProfile.id)
        .join(LaunchSubmission, LaunchSubmission.booking_id == LaunchBooking.id)
        .where(LaunchSubmission.id == submission.design_id)
    )


def _designs_for_draft(db: Session, booking: LaunchBooking, viewer: User) -> list[DesignOut]:
    """Approved designs a page can send as its draft."""
    drafting = booking.status in (BookingStatus.accepted, BookingStatus.changes_requested)
    if booking.is_design or viewer.role != Role.influencer or not drafting:
        return []
    out = []
    for design in _approved_designs(db, booking):
        made_by = db.get(LaunchBooking, design.booking_id)
        assert made_by is not None
        out.append(
            DesignOut(
                submission_id=design.id,
                designer_handle=made_by.influencer.handle,
                caption=design.caption,
                media_count=len(design.media_paths),
            )
        )
    return out


def booking_detail(db: Session, booking: LaunchBooking, viewer: User) -> BookingDetail:
    base = bookings_out(db, [booking], viewer)[0]
    submissions = db.scalars(
        select(LaunchSubmission)
        .where(LaunchSubmission.booking_id == booking.id)
        .order_by(LaunchSubmission.version)
    ).all()
    rows = db.execute(
        select(AuditLog, User.full_name, User.role)
        .outerjoin(User, User.id == AuditLog.actor_user_id)
        .where(AuditLog.entity_type == "launch_booking", AuditLog.entity_id == str(booking.id))
        .order_by(AuditLog.created_at, AuditLog.id)
    ).all()
    helped = {row.data[audit.ON_BEHALF_OF] for row, _, _ in rows if audit.ON_BEHALF_OF in row.data}
    names = {
        str(user_id): name
        for user_id, name in db.execute(select(User.id, User.full_name).where(User.id.in_(helped)))
    }
    timeline = []
    for row, name, role in rows:
        key = row.action.removeprefix("launch_booking.")
        data = row.data or {}
        note = data.get("reason") or data.get("note") or data.get("reference")
        actor = None if name is None else ("NextBanyan" if role == Role.admin else name)
        if someone := names.get(data.get(audit.ON_BEHALF_OF, "")):
            actor = f"NextBanyan for {someone}"
        text = DESIGN_TIMELINE_TEXT.get(key) if booking.is_design else None
        text = text or TIMELINE_TEXT.get(key, key.replace("_", " ").capitalize())
        timeline.append(
            TimelineEntry(
                at=row.created_at,
                action=text,
                actor=actor,
                note=str(note) if note else None,
            )
        )
    return BookingDetail(
        **base.model_dump(),
        submissions=[
            SubmissionOut(
                id=s.id,
                version=s.version,
                caption=s.caption,
                media_count=len(s.media_paths),
                media_link=s.media_link,
                designer_handle=_designer_handle(db, s),
                status=s.status,
                feedback=s.feedback,
                reviewed_at=s.reviewed_at,
                created_at=s.created_at,
            )
            for s in submissions
        ],
        designs=_designs_for_draft(db, booking, viewer),
        payouts=[payout_out(p) for p in _payouts(db, [booking.id])[booking.id]],
        timeline=timeline,
    )


def public_record(db: Session, page_id: uuid.UUID) -> int:
    """Launch posts this page delivered (for its public profile)."""
    return (
        db.scalar(
            select(func.count())
            .select_from(LaunchBooking)
            .where(
                LaunchBooking.influencer_id == page_id,
                LaunchBooking.status.in_(BOOKING_DELIVERED),
            )
        )
        or 0
    )
