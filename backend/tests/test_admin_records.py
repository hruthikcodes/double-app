"""Codes, bills, deals and bookings across everybody, and correcting them, for the team."""

from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.models import InvoiceCounter, Notification, OfferCode, Redemption
from app.models.enums import CodeStatus, RedemptionStatus, Role
from tests.conftest import ClientFor, MakeUser
from tests.factories import (
    make_business,
    make_campaign,
    make_code,
    make_deal,
    make_influencer,
    make_redemption,
)
from tests.scenario import World, offer_world

ADMIN = "/api/v1/admin"
V = RedemptionStatus.verified


def _error(res: Any) -> tuple[int, str]:
    return res.status_code, res.json()["error"]["code"]


def _second_business(db: Session, make_user: MakeUser) -> None:
    owner = make_user(Role.business_owner)
    business, branch = make_business(db, owner, "Paradise")
    campaign = make_campaign(db, business, [branch], owner, title="Biryani")
    page = make_influencer(db, make_user(Role.influencer), "hydfoodguide")
    deal = make_deal(db, campaign, page, slug="paradise-x-hydfoodguide")
    make_code(db, deal)
    make_redemption(db, deal, branch, owner, bill_number="PAR-9")


@pytest.mark.parametrize("role", [r for r in Role if r != Role.admin])
def test_only_admins(db: Session, make_user: MakeUser, client_for: ClientFor, role: Role) -> None:
    w = offer_world(db, make_user)
    code = make_code(db, w.deal)
    bill = make_redemption(db, w.deal, w.branch, w.staff)
    client = client_for(
        {Role.business_owner: w.owner, Role.influencer: w.influencer_user}.get(role, w.staff)
    )
    reason = {"reason": "Because"}
    assert client.get(f"{ADMIN}/codes").status_code == 403
    assert client.get(f"{ADMIN}/redemptions").status_code == 403
    assert client.post(f"{ADMIN}/codes/{code.id}/cancel", json=reason).status_code == 403
    assert client.post(f"{ADMIN}/redemptions/{bill.id}/cancel", json=reason).status_code == 403
    assert client.post(f"{ADMIN}/redemptions/{bill.id}/correct", json=reason).status_code == 403
    if role != Role.influencer:
        assert client.get("/api/v1/launch/bookings").status_code == 403


def test_finding_codes(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    w = offer_world(db, make_user, title="Dinner")
    _second_business(db, make_user)
    fresh = make_code(db, w.deal)
    make_code(db, w.deal, issued_at=clock.now() - timedelta(days=9))  # the job hasn't run yet
    bill = make_redemption(db, w.deal, w.branch, w.staff, bill_paise=120000)
    admin = client_for(make_user(Role.admin))

    def found(**params: Any) -> list[str]:
        res = admin.get(f"{ADMIN}/codes", params=params)
        assert res.status_code == 200, res.text
        return [f"{c['influencer_handle']} {c['status']}" for c in res.json()["items"]]

    assert len(found()) == 5
    mine = ["foodieraj expired", "foodieraj issued", "foodieraj redeemed"]
    assert sorted(found(q="@foodie")) == sorted(found(q="dinner")) == mine
    assert sorted(found(business_id=w.business.id)) == mine
    assert sorted(found(influencer_id=w.influencer.id)) == mine
    assert found(status="expired") == ["foodieraj expired"]
    assert sorted(found(status="issued")) == ["foodieraj issued", "hydfoodguide issued"]
    assert found(q=fresh.code[4:].lower()) == ["foodieraj issued"]  # without the prefix
    [used] = admin.get(f"{ADMIN}/codes", params={"q": bill.code.code}).json()["items"]
    assert (used["bill_amount_paise"], used["bill_status"]) == (120000, "pending")


def test_cancelling_a_code(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    w = offer_world(db, make_user)
    code = make_code(db, w.deal)
    used = make_redemption(db, w.deal, w.branch, w.staff)
    admin = client_for(make_user(Role.admin))
    url = f"{ADMIN}/codes/{code.id}/cancel"
    assert admin.post(url, json={"reason": " "}).status_code == 422
    res = admin.post(url, json={"reason": "Posted publicly"})
    assert res.json()["status"] == "void", res.text
    assert _error(admin.post(url, json={"reason": "Again"})) == (409, "code_closed")
    res = admin.post(f"{ADMIN}/codes/{used.code_id}/cancel", json={"reason": "Too late"})
    assert _error(res) == (409, "code_closed")
    redeem = {"branch_id": str(w.branch.id), "code": code.code}
    res = client_for(w.staff).post(
        "/api/v1/redeem", json={**redeem, "bill_number": "1", "bill_amount_paise": 50000}
    )
    assert _error(res) == (409, "code_void")


def test_finding_bills(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    w = offer_world(db, make_user, title="Dinner")
    _second_business(db, make_user)
    make_redemption(db, w.deal, w.branch, w.staff, bill_number="CM-1", status=V)
    make_redemption(db, w.deal, w.branch, w.staff, bill_number="CM-2")
    admin = client_for(make_user(Role.admin))

    def found(**params: Any) -> set[str]:
        items = admin.get(f"{ADMIN}/redemptions", params=params).json()["items"]
        return {b["bill_number"] for b in items}

    assert found() == {"CM-1", "CM-2", "PAR-9"}
    assert found(q="cm-") == found(q="mocha") == found(q="Dinner") == {"CM-1", "CM-2"}
    assert found(q="mocha", status="verified") == {"CM-1"}
    assert found(influencer_id=w.influencer.id) == {"CM-1", "CM-2"}
    assert found(business_id=w.business.id, status="pending") == {"CM-2"}


def _verified(db: Session, w: World, n: int, **more: Any) -> list[Redemption]:
    """Bills verified one after the other."""
    bills = []
    for i in range(n):
        at = clock.now() - timedelta(days=9) + timedelta(minutes=i)
        bills.append(
            make_redemption(db, w.deal, w.branch, w.staff, status=V, created_at=at, **more)
        )
    return bills


def test_correcting_a_verified_bill(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    w = offer_world(db, make_user)  # 12%
    [bill] = _verified(db, w, 1, bill_paise=1_200_000, bill_number="CM-1")
    other = make_redemption(db, w.deal, w.branch, w.staff, bill_number="CM-2")
    admin = client_for(make_user(Role.admin))
    url = f"{ADMIN}/redemptions/{bill.id}/correct"
    res = admin.post(url, json={"bill_amount_paise": 120_000, "reason": "Typed one zero too many"})
    assert res.status_code == 200, res.text
    assert (res.json()["bill_amount_paise"], res.json()["commission_paise"]) == (120_000, 14_400)
    assert (res.json()["status"], res.json()["double_fee_paise"]) == ("verified", 3000)

    taken = {"bill_number": " cm-2 ", "reason": "Wrong number"}
    assert _error(admin.post(url, json=taken)) == (409, "duplicate_bill")
    same = {"bill_number": "cm-1", "bill_amount_paise": 120_000, "reason": "Nothing new"}
    assert _error(admin.post(url, json=same)) == (409, "nothing_changed")
    assert admin.post(url, json={"bill_amount_paise": 0, "reason": "Zero"}).status_code == 422
    assert admin.post(url, json={"bill_amount_paise": 5}).status_code == 422  # say why
    db.expire_all()
    assert db.get(Redemption, bill.id).bill_number == "CM-1"  # type: ignore[union-attr]
    assert db.get(Redemption, other.id).bill_number == "CM-2"  # type: ignore[union-attr]

    told = db.scalars(select(Notification).where(Notification.type == "bill_changed")).all()
    assert {n.user_id for n in told} == {w.owner.id, w.influencer_user.id}
    assert "₹1,200" in told[0].body and "₹144" in told[0].body


def test_cancelling_a_bill_frees_its_part_of_the_fee_cap(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    w = offer_world(db, make_user, double_fee_cap_paise=6000)  # two bills' worth
    first, second, third = _verified(db, w, 3)
    admin = client_for(make_user(Role.admin))
    res = admin.post(f"{ADMIN}/redemptions/{first.id}/cancel", json={"reason": "Never paid"})
    assert res.status_code == 200, res.text
    assert (res.json()["status"], res.json()["notes"]) == ("rejected", "Never paid")
    assert res.json()["verified_at"] is None
    db.expire_all()
    fees = [db.get(Redemption, b.id).double_fee_paise for b in (first, second, third)]  # type: ignore[union-attr]
    assert fees == [0, 3000, 3000]
    again = admin.post(f"{ADMIN}/redemptions/{first.id}/cancel", json={"reason": "Twice"})
    assert _error(again) == (409, "bill_closed")
    # The creator's earnings follow: two bills of ₹600 at 12%.
    report = client_for(w.influencer_user).get("/api/v1/reports/influencer").json()
    assert report["earned_paise"] == 2 * 7200


def test_a_bill_on_an_invoice_stays(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    w = offer_world(db, make_user, double_fee_cap_paise=6000)
    first, _, third = _verified(db, w, 3)
    from app.services.redemptions import recompute_campaign_fees

    recompute_campaign_fees(db, w.campaign)
    db.commit()
    admin = client_for(make_user(Role.admin))
    whose = {"business_id": str(w.business.id)}
    res = admin.post(f"{ADMIN}/invoices", json={**whose, "campaign_id": str(w.campaign.id)})
    assert res.status_code == 201, res.text
    reason = {"reason": "Wrong"}
    url = f"{ADMIN}/redemptions/{first.id}"
    assert _error(admin.post(f"{url}/cancel", json=reason)) == (409, "invoiced")
    more = {"bill_amount_paise": 5000, **reason}
    assert _error(admin.post(f"{url}/correct", json=more)) == (409, "invoiced")
    # A new bill doesn't touch the fees that are on the invoice either.
    make_redemption(db, w.deal, w.branch, w.staff)
    recompute_campaign_fees(db, w.campaign)
    db.commit()
    db.expire_all()
    fees = db.scalars(select(Redemption.double_fee_paise).order_by(Redemption.created_at)).all()
    assert fees == [3000, 3000, 0, 0] and third is not None

    # Cancelling the invoice sets them free again.
    invoice_id = res.json()["id"]
    assert admin.post(f"{ADMIN}/invoices/{invoice_id}/void").status_code == 200
    assert admin.post(f"{url}/cancel", json=reason).status_code == 200
    assert db.scalar(select(InvoiceCounter.last_number)) is None  # it was only a draft


def test_all_deals(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    w = offer_world(db, make_user, title="Dinner")
    _second_business(db, make_user)
    admin = client_for(make_user(Role.admin))

    def found(client: Any, **params: Any) -> set[str]:
        items = client.get("/api/v1/deals", params=params).json()["items"]
        return {d["influencer"]["handle"] for d in items}

    assert found(admin) == {"foodieraj", "hydfoodguide"}
    assert found(admin, q="@foodie") == found(admin, q="mocha") == {"foodieraj"}
    assert found(admin, business_id=w.business.id) == {"foodieraj"}
    assert found(admin, influencer_id=w.influencer.id, status="accepted") == {"foodieraj"}
    # The filters never show anyone more than their own.
    assert found(client_for(w.owner), q="biryani") == set()
    assert found(client_for(w.influencer_user), q="paradise") == set()


def test_codes_expire_in_queries_too(db: Session, make_user: MakeUser) -> None:
    from app.services.codes import effective_status, has_status

    w = offer_world(db, make_user)
    make_code(db, w.deal)
    make_code(db, w.deal, issued_at=clock.now() - timedelta(days=9))
    make_redemption(db, w.deal, w.branch, w.staff)
    for status in CodeStatus:
        for code in db.scalars(select(OfferCode).where(has_status(status))):
            assert effective_status(code) == status
