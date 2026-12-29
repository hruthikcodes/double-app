from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.config import get_settings
from app.models import AuditLog, Notification, OfferCode, Redemption
from app.models.enums import CampaignStatus, CodeStatus, RedemptionStatus, Role
from tests.conftest import ClientFor, MakeUser
from tests.factories import assign_staff, make_business, make_code, make_redemption
from tests.scenario import offer_world


def _issue(client_for: ClientFor, slug: str, **body: str) -> str:
    r = client_for(None).post(f"/api/v1/offers/{slug}/codes", json=body)
    assert r.status_code == 201, r.text
    return r.json()["code"]


def _redeem(c, branch_id: object, code: str, bill: str = "B-1001", amount: int = 60000):
    return c.post(
        "/api/v1/redeem",
        json={
            "branch_id": str(branch_id),
            "code": code,
            "bill_number": bill,
            "bill_amount_paise": amount,
        },
    )


def test_redeem_happy_path(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    w = offer_world(db, make_user)  # 12% deal, as after the §12 counter-offer
    code = _issue(client_for, w.slug)
    clock.advance(timedelta(minutes=3))
    staff = client_for(w.staff)

    branches = staff.get("/api/v1/redeem/branches").json()
    assert [(b["name"], b["locality_name"]) for b in branches] == [
        ("Café Mocha Chandanagar", "Chandanagar")
    ]

    r = staff.post("/api/v1/redeem/lookup", json={"branch_id": str(w.branch.id), "code": code})
    assert r.status_code == 200, r.text
    assert r.json()["offer_text"] == "Free coffee with lunch"
    assert r.json()["influencer_handle"] == "foodieraj"
    assert r.json()["code_status"] == "issued"

    r = _redeem(staff, w.branch.id, code.lower().replace("-", " "))
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "pending"
    assert body["flag_reasons"] == []
    assert body["bill_number"] == "B-1001"
    assert body["bill_amount_paise"] == 60000
    assert body["commission_paise"] == 7200  # ₹72 at 12%
    assert body["double_fee_paise"] == 3000  # ₹30
    assert body["can_refund"] is True
    assert body["redeemed_by_name"] == "Sam Cashier"

    row = db.scalar(select(OfferCode).where(OfferCode.code == code))
    assert row is not None and row.status == CodeStatus.redeemed and row.redeemed_at is not None
    assert db.scalar(select(AuditLog.action).where(AuditLog.entity_type == "redemption")) == (
        "redemption.created"
    )

    today = staff.get("/api/v1/redeem/today", params={"branch_id": str(w.branch.id)}).json()
    assert [t["code"] for t in today] == [code]


def test_code_and_bill_can_only_be_used_once(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    w = offer_world(db, make_user)
    staff = client_for(w.staff)
    code = _issue(client_for, w.slug)
    clock.advance(timedelta(minutes=3))
    assert _redeem(staff, w.branch.id, code).status_code == 201

    r = _redeem(staff, w.branch.id, code, bill="B-2000")
    assert (r.status_code, r.json()["error"]["code"]) == (409, "code_used")
    lookup = staff.post("/api/v1/redeem/lookup", json={"branch_id": str(w.branch.id), "code": code})
    assert lookup.json()["error"]["code"] == "code_used"

    second = _issue(client_for, w.slug)
    clock.advance(timedelta(minutes=3))
    r = _redeem(staff, w.branch.id, second, bill=" b-1001 ")
    assert (r.status_code, r.json()["error"]["code"]) == (409, "duplicate_bill")
    # The failed attempt didn't burn the code.
    assert _redeem(staff, w.branch.id, second, bill="B-1002").status_code == 201


def test_redeem_validation(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    w = offer_world(db, make_user, min_bill_paise=30000)
    staff = client_for(w.staff)

    r = _redeem(staff, w.branch.id, "NXB-ZZZZZZ")
    assert (r.status_code, r.json()["error"]["code"]) == (404, "code_not_found")
    r = _redeem(staff, w.branch.id, "hello")
    assert r.json()["error"]["code"] == "code_not_found"

    expired = make_code(db, w.deal, issued_at=clock.now() - timedelta(hours=80))
    r = _redeem(staff, w.branch.id, expired.code)
    assert (r.status_code, r.json()["error"]["code"]) == (409, "code_expired")

    code = make_code(db, w.deal)
    r = _redeem(staff, w.branch.id, code.code, amount=29999)
    assert (r.status_code, r.json()["error"]["code"]) == (422, "bill_below_minimum")
    assert "₹300" in r.json()["error"]["message"]
    r = _redeem(staff, w.branch.id, code.code, amount=0)
    assert r.status_code == 422

    # A branch of the same business that isn't part of this campaign.
    from app.models import Branch
    from tests.factories import locality

    other = Branch(
        business_id=w.business.id,
        name="Café Mocha Miyapur",
        address="Miyapur X Roads",
        locality_id=locality(db, "Miyapur").id,
    )
    db.add(other)
    db.commit()
    assign_staff(db, w.staff, other)
    r = _redeem(staff, other.id, code.code)
    assert (r.status_code, r.json()["error"]["code"]) == (409, "wrong_branch")
    assert "Café Mocha" in r.json()["error"]["message"]

    # Staff of another business, influencers and the public can't redeem here.
    rival_owner = make_user(Role.business_owner)
    _, rival_branch = make_business(db, rival_owner, name="Rival", branch_area="KPHB")
    rival_staff = assign_staff(db, make_user(Role.business_staff), rival_branch)
    assert _redeem(client_for(rival_staff), w.branch.id, code.code).status_code == 403
    assert _redeem(client_for(w.influencer_user), w.branch.id, code.code).status_code == 403
    assert _redeem(client_for(None), w.branch.id, code.code).status_code == 401
    # The owner can redeem at their own branch.
    assert _redeem(client_for(w.owner), w.branch.id, code.code).status_code == 201

    w.branch.is_active = False
    db.commit()
    r = _redeem(staff, w.branch.id, make_code(db, w.deal).code, bill="B-9")
    assert (r.status_code, r.json()["error"]["code"]) == (409, "branch_inactive")
    w.branch.is_active = True
    w.campaign.status = CampaignStatus.cancelled
    db.commit()
    r = _redeem(staff, w.branch.id, make_code(db, w.deal).code, bill="B-10")
    assert (r.status_code, r.json()["error"]["code"]) == (409, "campaign_cancelled")


def test_paused_campaign_still_honours_issued_codes(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    w = offer_world(db, make_user)
    code = make_code(db, w.deal)
    w.campaign.status = CampaignStatus.paused
    db.commit()
    assert _redeem(client_for(w.staff), w.branch.id, code.code).status_code == 201


def _flags(db: Session, response) -> list[str]:
    assert response.status_code == 201, response.text
    return response.json()["flag_reasons"]


def test_fraud_flags(
    db: Session, make_user: MakeUser, client_for: ClientFor, monkeypatch: pytest.MonkeyPatch
) -> None:
    admin = make_user(Role.admin)
    w = offer_world(db, make_user, require_phone=True)
    staff = client_for(w.staff)

    # Redeemed within 60 seconds of issuing.
    quick = _issue(client_for, w.slug, phone="9876543210")
    r = _redeem(staff, w.branch.id, quick, bill="B-1")
    assert _flags(db, r) == ["fast_redeem"]
    assert r.json()["status"] == "flagged"
    note = db.scalar(select(Notification).where(Notification.user_id == admin.id))
    assert note is not None and note.type == "redemption_flagged"
    assert note.link == "/admin/bills?status=flagged"

    # The same phone redeems again in the same campaign.
    again = _issue(client_for, w.slug, phone="9876543210")
    clock.advance(timedelta(minutes=2))
    assert _flags(db, _redeem(staff, w.branch.id, again, bill="B-2")) == ["repeat_phone"]

    # Bill far above the campaign median (needs 3 earlier bills).
    clock.advance(timedelta(minutes=11))
    staff = client_for(w.staff)  # fresh login: access tokens last 15 minutes
    make_redemption(db, w.deal, w.branch, w.owner, bill_paise=60000)
    big = make_code(db, w.deal)
    r = _redeem(staff, w.branch.id, big.code, bill="B-3", amount=310000)
    assert _flags(db, r) == ["high_bill"]
    ok = make_code(db, w.deal)
    assert _flags(db, _redeem(staff, w.branch.id, ok.code, bill="B-4", amount=290000)) == []

    # One staff member redeeming too many codes in 10 minutes.
    monkeypatch.setattr(get_settings(), "staff_velocity_limit", 2)
    clock.advance(timedelta(minutes=11))
    staff = client_for(w.staff)
    first, second, third = (make_code(db, w.deal) for _ in range(3))
    assert _flags(db, _redeem(staff, w.branch.id, first.code, bill="B-5")) == []
    assert _flags(db, _redeem(staff, w.branch.id, second.code, bill="B-6")) == []
    assert _flags(db, _redeem(staff, w.branch.id, third.code, bill="B-7")) == ["staff_velocity"]


def test_refunds(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    w = offer_world(db, make_user)
    staff = client_for(w.staff)
    first = _redeem(staff, w.branch.id, make_code(db, w.deal).code, bill="B-1").json()
    second = _redeem(staff, w.branch.id, make_code(db, w.deal).code, bill="B-2").json()

    r = staff.post(f"/api/v1/redemptions/{first['id']}/refund", json={"note": "Customer returned"})
    assert r.status_code == 200, r.text
    assert (r.json()["status"], r.json()["double_fee_paise"]) == ("refunded", 0)
    assert r.json()["can_refund"] is False
    r = staff.post(f"/api/v1/redemptions/{first['id']}/refund", json={})
    assert (r.status_code, r.json()["error"]["code"]) == (409, "not_refundable")

    # Other businesses' staff can't touch it.
    rival_owner = make_user(Role.business_owner)
    _, rival_branch = make_business(db, rival_owner, name="Rival", branch_area="KPHB")
    rival_staff = assign_staff(db, make_user(Role.business_staff), rival_branch)
    r = client_for(rival_staff).post(f"/api/v1/redemptions/{second['id']}/refund", json={})
    assert r.status_code == 403

    clock.advance(timedelta(days=3, seconds=1))
    r = client_for(w.staff).post(f"/api/v1/redemptions/{second['id']}/refund", json={})
    assert (r.status_code, r.json()["error"]["code"]) == (409, "refund_window_closed")
    actions = db.scalars(select(AuditLog.action).where(AuditLog.action.like("redemption.%"))).all()
    assert "redemption.refunded" in actions


def test_today_list_is_per_branch_and_per_day(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    w = offer_world(db, make_user)
    staff = client_for(w.staff)
    _redeem(staff, w.branch.id, make_code(db, w.deal).code)
    url = "/api/v1/redeem/today"
    assert len(staff.get(url, params={"branch_id": str(w.branch.id)}).json()) == 1

    rival_owner = make_user(Role.business_owner)
    _, rival_branch = make_business(db, rival_owner, name="Rival", branch_area="KPHB")
    rival_staff = assign_staff(db, make_user(Role.business_staff), rival_branch)
    r = client_for(rival_staff).get(url, params={"branch_id": str(w.branch.id)})
    assert r.status_code == 403

    clock.advance(timedelta(days=1))
    assert client_for(w.staff).get(url, params={"branch_id": str(w.branch.id)}).json() == []
    assert db.scalar(select(Redemption.status)) == RedemptionStatus.pending
