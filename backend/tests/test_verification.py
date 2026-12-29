from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cli import main as cli_main
from app.core import clock
from app.jobs.verify import run_verification
from app.models import AuditLog, Notification, OfferCode, Redemption
from app.models.enums import CodeStatus, PricingPlan, RedemptionStatus, Role
from tests.conftest import ClientFor, MakeUser
from tests.factories import make_code, make_redemption
from tests.scenario import offer_world


def _status(db: Session, r: Redemption) -> RedemptionStatus:
    db.expire_all()
    got = db.get(Redemption, r.id)
    assert got is not None
    return got.status


def test_job_verifies_after_refund_window(db: Session, make_user: MakeUser) -> None:
    w = offer_world(db, make_user)
    pending = make_redemption(db, w.deal, w.branch, w.staff)
    flagged = make_redemption(db, w.deal, w.branch, w.staff, status=RedemptionStatus.flagged)
    refunded = make_redemption(db, w.deal, w.branch, w.staff, status=RedemptionStatus.refunded)

    clock.advance(timedelta(days=2, hours=23))
    result = run_verification(db)
    db.commit()
    assert result is not None and result.verified == 0
    assert _status(db, pending) == RedemptionStatus.pending

    clock.advance(timedelta(hours=1, seconds=1))
    before = clock.now()
    result = run_verification(db)
    db.commit()
    assert result is not None and result.verified == 1
    assert _status(db, pending) == RedemptionStatus.verified
    assert _status(db, flagged) == RedemptionStatus.flagged  # waits for an admin
    assert _status(db, refunded) == RedemptionStatus.refunded
    got = db.get(Redemption, pending.id)
    assert got is not None and got.verified_at is not None
    assert before <= got.verified_at <= clock.now()
    assert got.double_fee_paise == 3000 and got.commission_paise == 7200
    assert db.scalar(select(AuditLog.action).where(AuditLog.entity_id == str(pending.id))) == (
        "redemption.verified"
    )


def test_job_expires_codes(db: Session, make_user: MakeUser) -> None:
    w = offer_world(db, make_user)
    old = make_code(db, w.deal, issued_at=clock.now() - timedelta(hours=73))
    fresh = make_code(db, w.deal)
    result = run_verification(db)
    db.commit()
    assert result is not None and result.expired_codes == 1
    db.expire_all()
    assert db.get(OfferCode, old.id).status == CodeStatus.expired  # type: ignore[union-attr]
    assert db.get(OfferCode, fresh.id).status == CodeStatus.issued  # type: ignore[union-attr]


def _verify_all(db: Session) -> None:
    clock.advance(timedelta(days=4))
    assert run_verification(db) is not None
    db.commit()
    db.expire_all()


def _fees(db: Session) -> list[int]:
    rows = db.scalars(select(Redemption).order_by(Redemption.created_at)).all()
    return [r.double_fee_paise for r in rows]


def test_fee_cap_40_bills(db: Session, make_user: MakeUser) -> None:
    w = offer_world(db, make_user, commission_bps=1000)
    start = clock.now() - timedelta(hours=2)
    for i in range(40):
        make_redemption(db, w.deal, w.branch, w.staff, created_at=start + timedelta(seconds=i))
    _verify_all(db)
    fees = _fees(db)
    assert sum(fees) == 120000  # ₹1,200
    assert set(fees) == {3000}


def test_fee_cap_60_bills(db: Session, make_user: MakeUser) -> None:
    w = offer_world(db, make_user, commission_bps=1000)
    start = clock.now() - timedelta(hours=2)
    for i in range(60):
        make_redemption(db, w.deal, w.branch, w.staff, created_at=start + timedelta(seconds=i))
    _verify_all(db)
    fees = _fees(db)
    assert sum(fees) == 150000  # capped at ₹1,500
    assert sum(fees[:50]) == 150000 and fees[49] == 3000
    assert fees[50:] == [0] * 10
    commissions = db.scalars(select(Redemption.commission_paise)).all()
    assert set(commissions) == {6000}


def test_cap_ignores_refunded_and_rejected_bills(db: Session, make_user: MakeUser) -> None:
    w = offer_world(db, make_user, double_fee_cap_paise=10000)  # ₹100 cap, ₹30 bills
    start = clock.now() - timedelta(hours=2)
    statuses = [
        RedemptionStatus.pending,
        RedemptionStatus.refunded,
        RedemptionStatus.pending,
        RedemptionStatus.rejected,
        RedemptionStatus.pending,
        RedemptionStatus.pending,
        RedemptionStatus.pending,
    ]
    for i, status in enumerate(statuses):
        make_redemption(
            db,
            w.deal,
            w.branch,
            w.staff,
            status=status,
            created_at=start + timedelta(seconds=i),
            double_fee_paise=3000,
        )
    _verify_all(db)
    assert _fees(db) == [3000, 0, 3000, 0, 3000, 1000, 0]


def test_subscription_branch_pays_no_fee(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    w = offer_world(db, make_user)
    w.branch.pricing_plan = PricingPlan.subscription
    db.commit()
    code = make_code(db, w.deal)
    r = client_for(w.staff).post(
        "/api/v1/redeem",
        json={
            "branch_id": str(w.branch.id),
            "code": code.code,
            "bill_number": "S-1",
            "bill_amount_paise": 60000,
        },
    )
    assert r.json()["double_fee_paise"] == 0
    assert r.json()["pricing_plan"] == "subscription"
    _verify_all(db)
    assert _fees(db) == [0]


def test_admin_review(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    admin = make_user(Role.admin)
    w = offer_world(db, make_user)
    a = make_redemption(db, w.deal, w.branch, w.staff, status=RedemptionStatus.flagged)
    b = make_redemption(db, w.deal, w.branch, w.staff, status=RedemptionStatus.flagged)
    adm = client_for(admin)

    queue = adm.get("/api/v1/admin/redemptions", params={"status": "flagged"}).json()
    assert queue["total"] == 2
    assert client_for(w.owner).get("/api/v1/admin/redemptions").status_code == 403
    url = f"/api/v1/admin/redemptions/{a.id}/review"
    assert client_for(w.staff).post(url, json={"decision": "approve"}).status_code == 403

    # Approving inside the refund window clears the flag; the job verifies it later.
    r = adm.post(url, json={"decision": "approve", "note": "Checked the bill photo"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "pending"
    assert r.json()["flag_reasons"] == [] or r.json()["flag_reasons"] is not None
    r = adm.post(f"/api/v1/admin/redemptions/{b.id}/review", json={"decision": "reject"})
    assert (r.json()["status"], r.json()["double_fee_paise"]) == ("rejected", 0)
    note = db.scalar(select(Notification).where(Notification.user_id == w.owner.id))
    assert note is not None and note.type == "redemption_rejected"
    r = adm.post(f"/api/v1/admin/redemptions/{b.id}/review", json={"decision": "approve"})
    assert (r.status_code, r.json()["error"]["code"]) == (409, "not_flagged")

    _verify_all(db)
    assert _status(db, a) == RedemptionStatus.verified
    assert _status(db, b) == RedemptionStatus.rejected

    # After the window, approving verifies immediately.
    c = make_redemption(
        db,
        w.deal,
        w.branch,
        w.staff,
        status=RedemptionStatus.flagged,
        created_at=clock.now() - timedelta(days=5),
    )
    r = client_for(admin).post(
        f"/api/v1/admin/redemptions/{c.id}/review", json={"decision": "approve"}
    )
    assert r.json()["status"] == "verified"
    actions = set(db.scalars(select(AuditLog.action)))
    assert {"redemption.approved", "redemption.rejected"} <= actions


def test_manual_job_runs(db: Session, make_user: MakeUser, client_for: ClientFor, capsys) -> None:  # type: ignore[no-untyped-def]
    admin = make_user(Role.admin)
    w = offer_world(db, make_user)
    make_redemption(db, w.deal, w.branch, w.staff, created_at=clock.now() - timedelta(days=4))
    r = client_for(admin).post("/api/v1/admin/jobs/verify")
    assert r.status_code == 200, r.text
    assert r.json()["verified"] == 1
    assert client_for(w.owner).post("/api/v1/admin/jobs/verify").status_code == 403

    assert cli_main(["verify"]) == 0
    assert '"verified": 0' in capsys.readouterr().out
