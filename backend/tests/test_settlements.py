from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.models import AuditLog, Notification
from app.models.enums import RedemptionStatus, Role
from tests.conftest import ClientFor, MakeUser
from tests.factories import make_influencer, make_redemption
from tests.scenario import offer_world


def test_statement_payout_and_confirmation(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    w = offer_world(db, make_user)
    for _ in range(2):
        make_redemption(db, w.deal, w.branch, w.staff, status=RedemptionStatus.verified)
    period = clock.period_of(clock.now())
    owner = client_for(w.owner)

    s = owner.get("/api/v1/settlements/statement", params={"period": period}).json()
    assert s["verified_bills"] == 2 and s["commission_paise"] == 14400
    assert s["rows"][0]["handle"] == "foodieraj"
    assert s["balances"][0]["outstanding_paise"] == 14400
    assert (
        owner.get("/api/v1/settlements/statement", params={"period": "2026-13"}).status_code == 422
    )

    r = owner.post(
        "/api/v1/payouts",
        json={
            "influencer_id": str(w.influencer.id),
            "period": period,
            "amount_paise": 10000,
            "reference": "UPI 1111",
        },
    )
    assert r.status_code == 201, r.text
    payout = r.json()
    assert payout["recorded_by_name"] == "Mona Owner"
    note = db.scalar(select(Notification).where(Notification.user_id == w.influencer_user.id))
    assert note is not None and note.type == "payment_recorded" and "₹100" in note.title

    # Only the payee confirms, once.
    stranger_user = make_user(Role.influencer)
    make_influencer(db, stranger_user, "someoneelse")
    stranger = client_for(stranger_user)
    assert stranger.post(f"/api/v1/payouts/{payout['id']}/confirm").status_code == 403
    assert owner.post(f"/api/v1/payouts/{payout['id']}/confirm").status_code == 403
    inf = client_for(w.influencer_user)
    assert inf.post(f"/api/v1/payouts/{payout['id']}/confirm").status_code == 200
    r = inf.post(f"/api/v1/payouts/{payout['id']}/confirm")
    assert (r.status_code, r.json()["error"]["code"]) == (409, "already_confirmed")

    balances = owner.get("/api/v1/settlements/balances").json()
    assert balances[0]["paid_paise"] == 10000 and balances[0]["confirmed_paise"] == 10000
    assert balances[0]["outstanding_paise"] == 4400
    assert inf.get("/api/v1/payouts").json()["total"] == 1
    assert owner.get("/api/v1/payouts").json()["total"] == 1
    assert stranger.get("/api/v1/payouts").json()["total"] == 0
    actions = set(db.scalars(select(AuditLog.action).where(AuditLog.entity_type == "payout")))
    assert actions == {"payout.recorded", "payout.confirmed"}


def test_payout_validation(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    w = offer_world(db, make_user)
    stranger = make_influencer(db, make_user(Role.influencer), "notworkedwith")
    owner = client_for(w.owner)
    body = {
        "influencer_id": str(stranger.id),
        "period": clock.period_of(clock.now()),
        "amount_paise": 1000,
        "reference": "UPI",
    }
    assert owner.post("/api/v1/payouts", json=body).status_code == 422
    body["influencer_id"] = str(w.influencer.id)
    assert owner.post("/api/v1/payouts", json={**body, "amount_paise": 0}).status_code == 422
    assert owner.post("/api/v1/payouts", json={**body, "reference": " "}).status_code == 422
    assert client_for(w.staff).post("/api/v1/payouts", json=body).status_code == 403
    admin = client_for(make_user(Role.admin))
    assert admin.post("/api/v1/payouts", json=body).status_code == 422  # must name a business
    r = admin.post("/api/v1/payouts", json={**body, "business_id": str(w.business.id)})
    assert r.status_code == 201
