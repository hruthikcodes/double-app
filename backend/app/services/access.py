"""Ownership checks. Role checks happen in `app/api/deps.py`; these answer "is it *yours*?".

Convention: 404 when the thing doesn't exist, 403 when it exists but belongs to someone else.
Admins pass every ownership check.

`lock=True` is for requests that change something: it holds the row until the request finishes, so a
double click or two people acting at once run one after the other, each seeing the latest state.
Launch bookings lock their campaign first and then the booking, always in that order: slots can't be
filled twice, and two requests can't wait for each other forever.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError, forbidden, not_found
from app.models import (
    Branch,
    BranchStaff,
    Business,
    Campaign,
    Deal,
    InfluencerProfile,
    LaunchBooking,
    LaunchCampaign,
    LaunchPayout,
    LaunchSubmission,
    PageGroup,
    User,
)
from app.models.enums import BOOKING_COMMITTED, Role, SubmissionStatus


def is_admin(user: User) -> bool:
    return user.role == Role.admin


def business_for(db: Session, user: User, business_id: uuid.UUID) -> Business:
    business = db.get(Business, business_id)
    if business is None:
        raise not_found("Business")
    if is_admin(user) or (user.role == Role.business_owner and business.owner_user_id == user.id):
        return business
    raise forbidden("This business isn't yours.")


def my_business(db: Session, user: User) -> Business:
    """The signed-in owner's business (owners have one business in v1)."""
    business = db.scalar(
        select(Business)
        .where(Business.owner_user_id == user.id)
        .order_by(Business.created_at)
        .limit(1)
    )
    if business is None:
        raise AppError(404, "no_business", "Set up your business first.")
    return business


def resolve_business(db: Session, user: User, business_id: uuid.UUID | None) -> Business:
    """Owners act on their own business; admins must name one."""
    if is_admin(user):
        if business_id is None:
            raise AppError(422, "validation_error", "Choose a business.")
        return business_for(db, user, business_id)
    business = my_business(db, user)
    if business_id is not None and business_id != business.id:
        raise forbidden("This business isn't yours.")
    return business


def branch_for(db: Session, user: User, branch_id: uuid.UUID) -> Branch:
    branch = db.get(Branch, branch_id)
    if branch is None:
        raise not_found("Branch")
    business_for(db, user, branch.business_id)
    return branch


def redeemable_branch_ids(db: Session, user: User) -> set[uuid.UUID] | None:
    """Branches where this user may redeem codes. `None` means any branch (admins)."""
    if is_admin(user):
        return None
    if user.role == Role.business_staff:
        return set(db.scalars(select(BranchStaff.branch_id).where(BranchStaff.user_id == user.id)))
    if user.role == Role.business_owner:
        return set(
            db.scalars(
                select(Branch.id)
                .join(Business, Business.id == Branch.business_id)
                .where(Business.owner_user_id == user.id)
            )
        )
    return set()


def assert_can_redeem_at(db: Session, user: User, branch_id: uuid.UUID) -> Branch:
    branch = db.get(Branch, branch_id)
    if branch is None:
        raise not_found("Branch")
    allowed = redeemable_branch_ids(db, user)
    if allowed is not None and branch_id not in allowed:
        raise forbidden("You can't redeem codes at this branch.")
    if not branch.is_active:
        raise AppError(409, "branch_inactive", "This branch is not active.")
    return branch


def lock_row[T](db: Session, row: T) -> T:
    """Lock a row for this request and reload it, in case it changed while we waited.

    `key_share` still lets others add rows that point at it, such as a visitor's click on a
    tracking link."""
    db.refresh(row, with_for_update={"key_share": True, "of": type(row)})
    return row


def campaign_for(
    db: Session, user: User, campaign_id: uuid.UUID, *, lock: bool = False
) -> Campaign:
    campaign = db.get(Campaign, campaign_id)
    if campaign is None:
        raise not_found("Campaign")
    if is_admin(user) or (
        user.role == Role.business_owner and campaign.business.owner_user_id == user.id
    ):
        return lock_row(db, campaign) if lock else campaign
    raise forbidden("This campaign isn't yours.")


def my_influencer_profile(db: Session, user: User, *, lock: bool = False) -> InfluencerProfile:
    profile = db.scalar(select(InfluencerProfile).where(InfluencerProfile.user_id == user.id))
    if profile is None:
        raise AppError(404, "no_profile", "Create your influencer profile first.")
    return lock_row(db, profile) if lock else profile


def deal_for(db: Session, user: User, deal_id: uuid.UUID, *, lock: bool = False) -> Deal:
    deal = db.get(Deal, deal_id)
    if deal is None:
        raise not_found("Deal")
    if (
        is_admin(user)
        or (user.role == Role.business_owner and deal.campaign.business.owner_user_id == user.id)
        or (user.role == Role.influencer and deal.influencer.user_id == user.id)
    ):
        return lock_row(db, deal) if lock else deal
    raise forbidden("This deal isn't yours.")


def launch_campaign_for(
    db: Session, user: User, campaign_id: uuid.UUID, *, lock: bool = False
) -> LaunchCampaign:
    campaign = db.get(LaunchCampaign, campaign_id)
    if campaign is None:
        raise not_found("Launch campaign")
    if is_admin(user) or (
        user.role == Role.business_owner and campaign.business.owner_user_id == user.id
    ):
        return lock_row(db, campaign) if lock else campaign
    raise forbidden("This campaign isn't yours.")


def booking_for(
    db: Session, user: User, booking_id: uuid.UUID, *, lock: bool = False
) -> LaunchBooking:
    """The brand that owns the campaign, the page that got the offer, and admins."""
    booking = db.get(LaunchBooking, booking_id)
    if booking is None:
        raise not_found("Booking")
    if (
        is_admin(user)
        or (user.role == Role.business_owner and booking.campaign.business.owner_user_id == user.id)
        or (user.role == Role.influencer and booking.influencer.user_id == user.id)
    ):
        if lock:
            lock_row(db, booking.campaign)
            lock_row(db, booking)
        return booking
    raise forbidden("This booking isn't yours.")


def submission_for(db: Session, user: User, submission_id: uuid.UUID) -> LaunchSubmission:
    """A draft: whoever may see its booking. An approved design is also open to the pages booked in
    the same wave, because they may post it."""
    submission = db.get(LaunchSubmission, submission_id)
    booking = db.get(LaunchBooking, submission.booking_id) if submission else None
    if submission is None or booking is None:
        raise not_found("Draft")
    if (
        booking.is_design
        and submission.status == SubmissionStatus.approved
        and user.role == Role.influencer
        and db.scalar(
            select(LaunchBooking.id)
            .join(InfluencerProfile, InfluencerProfile.id == LaunchBooking.influencer_id)
            .where(
                InfluencerProfile.user_id == user.id,
                LaunchBooking.wave_id == booking.wave_id,
                LaunchBooking.status.in_(BOOKING_COMMITTED),
            )
        )
    ):
        return submission
    booking_for(db, user, booking.id)
    return submission


def launch_payout_for(db: Session, user: User, payout_id: uuid.UUID) -> LaunchPayout:
    payout = db.get(LaunchPayout, payout_id)
    if payout is None:
        raise not_found("Payment")
    booking_for(db, user, payout.booking_id)
    return payout


def page_group_for(db: Session, user: User, group_id: uuid.UUID) -> PageGroup:
    group = db.get(PageGroup, group_id)
    if group is None:
        raise not_found("Saved group")
    business_for(db, user, group.business_id)
    return group
