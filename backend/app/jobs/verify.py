"""Hourly verification job (BRIEF §7.7).

- Marks issued codes past their expiry as `expired`.
- Moves `pending` redemptions whose refund window has passed to `verified`. Flagged ones wait for an
  admin; refunded and rejected ones never count.
- Recomputes NextBanyan fees for every touched campaign, in verification order.
- Deletes sessions and reset links that expired over a week ago.
- Launch Campaigns: expires unanswered offers (their slots go to the next best pages), decides
  bonuses whose results window has closed, and reminds approved pages when their window opens.
- Then asks Razorpay about payment pages still open, in case a payment's message got lost, and
  reads the connected Instagram accounts that are due (once a day each).
- Tells admins when something is wrong with the server, such as backups that stopped.

Every run is kept in `job_runs` for a month: admins see the last one on the System page.

Run it by hand with:  uv run python -m app.jobs.verify
"""

import argparse
import json
import logging
import sys
from datetime import datetime, timedelta

from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from app.core import clock
from app.core.db import session_factory
from app.models import Campaign, OfferCode, Redemption
from app.models.enums import CodeStatus, RedemptionStatus
from app.schemas.redemption import VerifyResult
from app.services import audit, auth, instagram_accounts, launch_bookings, payments, system
from app.services.redemptions import recompute_campaign_fees

log = logging.getLogger("double.jobs.verify")
LOCK_KEY = 4_242_017  # pg advisory lock: one verification run at a time


def run_verification(db: Session, now: datetime | None = None) -> VerifyResult | None:
    """Returns None when another run holds the lock. The caller commits."""
    if not db.scalar(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": LOCK_KEY}):
        return None
    now = now or clock.now()
    expired = db.execute(
        update(OfferCode)
        .where(OfferCode.status == CodeStatus.issued, OfferCode.expires_at <= now)
        .values(status=CodeStatus.expired, updated_at=now)
        .execution_options(synchronize_session=False)
    ).rowcount

    due: list[Redemption] = []
    rows = db.execute(
        select(Redemption, Campaign.refund_window_days)
        .join(Campaign, Campaign.id == Redemption.campaign_id)
        .where(Redemption.status == RedemptionStatus.pending)
        .order_by(Redemption.created_at, Redemption.id)
        .with_for_update(of=Redemption)
    ).all()
    for redemption, window_days in rows:
        if redemption.created_at + timedelta(days=window_days) <= now:
            redemption.status = RedemptionStatus.verified
            redemption.verified_at = now
            due.append(redemption)
            audit.record(
                db,
                actor_id=None,
                action="redemption.verified",
                entity_type="redemption",
                entity_id=redemption.id,
                data={"by": "verification_job"},
            )
    campaign_ids = {r.campaign_id for r in due}
    for campaign_id in sorted(campaign_ids, key=str):
        campaign = db.get(Campaign, campaign_id)
        assert campaign is not None
        recompute_campaign_fees(db, campaign)
    offers_expired = launch_bookings.expire_offers(db, now)
    bonuses_decided = launch_bookings.settle_due_bonuses(db, now)
    reminders_sent = launch_bookings.send_window_reminders(db, now)
    auth.purge_expired(db, now)
    return VerifyResult(
        verified=len(due),
        expired_codes=expired or 0,
        campaigns_recomputed=len(campaign_ids),
        launch_offers_expired=offers_expired,
        launch_bonuses_decided=bonuses_decided,
        launch_reminders_sent=reminders_sent,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify redemptions whose refund window passed.")
    parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    with session_factory()() as db:
        run = system.job_started(db)
        try:
            result = _run_everything(db)
        except Exception as exc:
            db.rollback()
            system.job_finished(db, run, {}, exc)
            raise
        system.job_finished(db, run, result)
    print(json.dumps(result))
    return 0


def _run_everything(db: Session) -> dict[str, int]:
    result = run_verification(db)
    if result is None:
        log.warning("Another verification run is in progress; skipping.")
        return {}
    db.commit()
    log.info("verified=%s expired_codes=%s", result.verified, result.expired_codes)
    if paid := payments.check_open(db, clock.now()):
        log.info("booked %s online payments nobody had told us about", paid)
    if read := instagram_accounts.sync_due(db, clock.now()):
        log.info("read %s Instagram accounts", read)
    system.tell_admins(db)
    db.commit()
    return {**result.model_dump(), "online_payments_found": paid, "instagram_accounts_read": read}


if __name__ == "__main__":
    sys.exit(main())
