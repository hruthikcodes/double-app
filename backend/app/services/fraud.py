"""Fraud checks run when a code is redeemed (BRIEF §7.6). A flagged redemption still counts as
pending for the customer and the till, but waits for an admin instead of auto-verifying."""

from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Campaign, OfferCode, Redemption, User
from app.models.enums import RedemptionStatus

LIVE = (RedemptionStatus.pending, RedemptionStatus.flagged, RedemptionStatus.verified)

FLAG_LABELS = {
    "repeat_phone": "The same phone number already redeemed a code in this campaign.",
    "fast_redeem": "Redeemed within a minute of the code being issued.",
    "staff_velocity": "This staff member redeemed many codes in the last 10 minutes.",
    "high_bill": "The bill is far above this campaign's usual (median) bill.",
}


def flags_for(
    db: Session,
    *,
    code: OfferCode,
    campaign: Campaign,
    user: User,
    bill_amount_paise: int,
    now: datetime,
) -> list[str]:
    settings = get_settings()
    reasons: list[str] = []

    if code.phone_hash:
        earlier = db.scalar(
            select(func.count())
            .select_from(Redemption)
            .join(OfferCode, OfferCode.id == Redemption.code_id)
            .where(
                Redemption.campaign_id == campaign.id,
                OfferCode.phone_hash == code.phone_hash,
                Redemption.status != RedemptionStatus.rejected,
            )
        )
        if earlier:
            reasons.append("repeat_phone")

    if now - code.issued_at < timedelta(seconds=settings.fast_redeem_seconds):
        reasons.append("fast_redeem")

    recent = db.scalar(
        select(func.count())
        .select_from(Redemption)
        .where(
            Redemption.redeemed_by_user_id == user.id,
            Redemption.created_at >= now - timedelta(minutes=10),
        )
    )
    if (recent or 0) >= settings.staff_velocity_limit:
        reasons.append("staff_velocity")

    samples, median = db.execute(
        select(
            func.count(),
            func.percentile_cont(0.5).within_group(Redemption.bill_amount_paise),
        ).where(Redemption.campaign_id == campaign.id, Redemption.status.in_(LIVE))
    ).one()
    if (
        samples >= settings.high_bill_min_samples
        and median is not None
        and bill_amount_paise > settings.high_bill_multiplier * float(median)
    ):
        reasons.append("high_bill")
    return reasons
