"""All money across the platform, for the team."""

from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.models import AuditLog, Notification, User
from app.models.enums import RedemptionStatus, Role
from tests.conftest import ClientFor, MakeUser
from tests.factories import make_redemption
from tests.scenario import offer_world
from tests.test_launch_bookings import DAY, _advance, _setup, _to_published
from tests.test_launch_invoices import _action, _invoice
from tests.test_payments import (  # noqa: F401 (gateway is a fixture)
    FakeRazorpay,
    _error,
    _fee_invoice,
    _payment,
    _webhook,
    gateway,
)

MONEY = "/api/v1/admin/money"


@pytest.mark.parametrize("role", [r for r in Role if r != Role.admin])
def test_only_admins(make_user: MakeUser, client_for: ClientFor, role: Role) -> None:
    client = client_for(make_user(role))
    for path in ("", "/owed", "/online"):
        assert client.get(MONEY + path).status_code == 403
    url = f"{MONEY}/online/{make_user(role).id}/refunded"
    assert client.post(url, json={"reference": "x"}).status_code == 403


def test_every_kind_of_money_in_one_list(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    s = _setup(db, make_user, client_for, pages=1, title="Movie night")
    ops, cid = s["ops"], s["cid"]
    ledger = f"/api/v1/launch/campaigns/{cid}/ledger"
    ops.post(ledger, json={"kind": "funding", "amount_paise": 600_000, "reference": "NEFT-1"})
    ops.post(ledger, json={"kind": "refund", "amount_paise": 10_000, "reference": "NEFT-2"})
    bid = _to_published(db, s)
    assert ops.post(f"/api/v1/launch/bookings/{bid}/verify").status_code == 200
    res = ops.post(
        f"/api/v1/launch/bookings/{bid}/payouts",
        json={"kind": "base", "amount_paise": 350_000, "reference": "UPI-3"},
    )
    assert res.status_code == 201, res.text

    w = offer_world(db, make_user)
    invoice = _fee_invoice(db, w, ops)
    assert ops.post(f"/api/v1/admin/invoices/{invoice['id']}/mark-paid").status_code == 200
    body = {
        "business_id": str(w.business.id),
        "influencer_id": str(w.influencer.id),
        "period": clock.period_of(clock.now()),
        "amount_paise": 7200,
        "reference": "UPI-5",
    }
    assert ops.post("/api/v1/payouts", json=body).status_code == 201

    page = ops.get(MONEY).json()
    found = {m["kind"]: m for m in page["items"]}
    assert page["total"] == 5
    assert page["totals"] == {
        "received": 600_000,
        "returned": 10_000,
        "page": 350_000,
        "invoice": invoice["total_paise"],
        "creator": 7200,
    }
    assert found["received"]["business_name"] == "Sunrise Pictures"
    assert (found["received"]["about"], found["received"]["handle"]) == ("Movie night", None)
    assert found["received"]["link"] == f"/admin/launch/{cid}"
    assert (found["page"]["handle"], found["page"]["link"]) == (
        "page0",
        f"/admin/launch/bookings/{bid}",
    )
    assert found["invoice"]["about"] == invoice["number"]
    assert (found["creator"]["handle"], found["creator"]["confirmed_at"]) == ("foodieraj", None)

    def kinds(**params: Any) -> list[str]:
        return sorted(m["kind"] for m in ops.get(MONEY, params=params).json()["items"])

    assert kinds(kind="page") == ["page"]
    assert kinds(q="mocha") == ["creator", "invoice"]
    assert kinds(q="@page0") == ["page"]
    assert kinds(q="upi-") == ["creator", "page"]
    today = clock.to_ist(clock.now()).date()
    assert kinds(start=today) == ["creator", "invoice", "page"]
    assert kinds(end=today - DAY) == ["received", "returned"]
    # The totals still cover every kind, so the tabs can show them.
    assert ops.get(MONEY, params={"kind": "page"}).json()["totals"] == page["totals"]


def test_who_still_owes_what(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    w = offer_world(db, make_user)
    ops = client_for(make_user(Role.admin))
    assert ops.get(f"{MONEY}/owed").json() == []
    invoice = _fee_invoice(db, w, ops)  # and a verified bill with ₹72 commission
    make_redemption(
        db, w.deal, w.branch, w.staff, status=RedemptionStatus.verified, double_fee_paise=3000
    )
    [row] = ops.get(f"{MONEY}/owed").json()
    assert row == {
        "business_id": str(w.business.id),
        "business_name": "Café Mocha",
        "commission_paise": 14_400,
        "invoices_paise": invoice["total_paise"],
        "unbilled_fees_paise": 3000,
    }


def test_a_refund_is_done_once(
    db: Session,
    make_user: MakeUser,
    client_for: ClientFor,
    gateway: FakeRazorpay,  # noqa: F811
) -> None:
    w = offer_world(db, make_user)
    ops, owner = client_for(make_user(Role.admin)), client_for(w.owner)
    invoice = _fee_invoice(db, w, ops)
    assert owner.post(f"/api/v1/invoices/{invoice['id']}/pay").status_code == 200
    payment = _payment(db)
    url = f"{MONEY}/online/{payment.id}/refunded"
    done = {"reference": "rfnd_1"}
    assert _error(ops.post(url, json=done)) == (409, "booked")
    # Marked paid by hand while the page was open, then paid online too.
    ops.post(f"/api/v1/admin/invoices/{invoice['id']}/mark-paid")
    gateway.pay(payment.link_id)
    assert _webhook(client_for(None), payment.link_id) == 200

    assert ops.get("/api/v1/admin/overview").json()["refunds_due"] == 1
    [row] = ops.get(f"{MONEY}/online", params={"refund_due": True}).json()["items"]
    assert row["problem"] and row["refunded_at"] is None
    assert (row["paid_by"], row["about"]) == ("Mona Owner", f"Invoice {invoice['number']}")
    assert ops.post(url, json={"reference": " "}).status_code == 422
    assert ops.post(url, json=done).status_code == 204
    assert _error(ops.post(url, json=done)) == (409, "already_refunded")
    assert ops.get("/api/v1/admin/overview").json()["refunds_due"] == 0
    assert ops.get(f"{MONEY}/online", params={"refund_due": True}).json()["total"] == 0
    [row] = ops.get(f"{MONEY}/online").json()["items"]
    assert row["refund_reference"] == "rfnd_1"
    seen = owner.post(f"/api/v1/payments/{payment.id}/check").json()
    assert (seen["is_refund_due"], seen["refunded_at"] is not None) == (False, True)
    action = select(AuditLog.action).where(AuditLog.action == "payment.refunded")
    assert db.scalars(action).all() == ["payment.refunded"]


# ---- recorded by mistake ---------------------------------------------------------------------


OOPS = {"reason": "Typed the wrong amount"}


def _undo(ops: TestClient, **where: Any) -> Any:
    """Takes back the only payment there is of this kind."""
    [row] = ops.get(MONEY, params=where).json()["items"]
    return ops.post(f"{MONEY}/{row['kind']}/{row['id']}/undo", json=OOPS)


def _told(db: Session, user: User) -> list[str]:
    db.expire_all()
    stmt = select(Notification.title).where(
        Notification.user_id == user.id, Notification.type == "payment_removed"
    )
    return list(db.scalars(stmt.order_by(Notification.created_at)))


def test_undoing_a_payment_to_a_page(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    s = _setup(db, make_user, client_for, pages=1, title="Movie night")
    ops = s["ops"]
    bid = _to_published(db, s)
    ops.post(f"/api/v1/launch/bookings/{bid}/verify")
    url = f"/api/v1/launch/bookings/{bid}/payouts"
    wrong = {"kind": "base", "amount_paise": 35_000, "reference": "UPI-3"}
    assert ops.post(url, json=wrong).status_code == 201
    assert ops.get("/api/v1/admin/launch/queue").json()["payouts_due"] == []
    right = {**wrong, "amount_paise": 350_000}
    assert _error(ops.post(url, json=right)) == (409, "already_paid")
    db.rollback()

    assert _undo(ops, kind="page").status_code == 204
    [due] = ops.get("/api/v1/admin/launch/queue").json()["payouts_due"]
    assert (due["kind"], due["amount_paise"]) == ("base", 350_000)
    assert ops.post(url, json=right).status_code == 201
    assert _told(db, s["users"][0]) == ["₹350 paid to you for Movie night was recorded by mistake"]
    said = [e["text"] for e in ops.get("/api/v1/admin/activity").json()["items"]]
    assert "removed the payment of ₹350 to @page0 for Movie night: a mistake" in said


def test_undoing_a_payment_to_a_creator(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    w = offer_world(db, make_user)
    make_redemption(db, w.deal, w.branch, w.staff, status=RedemptionStatus.verified)
    ops, creator = client_for(make_user(Role.admin)), client_for(w.influencer_user)
    body = {
        "business_id": str(w.business.id),
        "influencer_id": str(w.influencer.id),
        "period": clock.period_of(clock.now()),
        "amount_paise": 72_000,
        "reference": "UPI-5",
    }
    payout = ops.post("/api/v1/payouts", json=body).json()
    assert creator.post(f"/api/v1/payouts/{payout['id']}/confirm").status_code == 200
    earnings = f"/api/v1/admin/influencers/{w.influencer.id}/earnings"
    assert ops.get(earnings).json()["local"]["outstanding_paise"] == 7200 - 72_000
    assert ops.get(earnings).json()["launch"]["rows"] == []
    assert creator.get(earnings).status_code == 403

    assert _undo(ops).status_code == 204
    again = ops.post(f"{MONEY}/creator/{payout['id']}/undo", json=OOPS)
    assert _error(again) == (404, "not_found")
    assert ops.get(earnings).json()["local"]["outstanding_paise"] == 7200
    title = "₹720 from Café Mocha to @foodieraj was recorded by mistake"
    assert _told(db, w.owner) == _told(db, w.influencer_user) == [title]
    # The payment is gone, but the log still says what it was and finds it for both.
    for about in ({"business_id": w.business.id}, {"creator_id": w.influencer.id}):
        rows = ops.get("/api/v1/admin/activity", params={"area": "money", **about}).json()["items"]
        assert [r["text"] for r in rows] == [
            "removed the payment of ₹720 from Café Mocha to @foodieraj: a mistake",
            "confirmed that @foodieraj got the money from Café Mocha: ₹720",
            "recorded what Café Mocha paid @foodieraj: ₹720",
        ]
    assert {"label": "Reason", "value": OOPS["reason"], "old": None} in rows[0]["details"]


def test_undoing_money_for_a_campaign_reopens_its_invoice(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    s = _setup(db, make_user, client_for, pages=1)
    ops, cid = s["ops"], s["cid"]
    ledger = f"/api/v1/launch/campaigns/{cid}/ledger"
    bid = _to_published(db, s)
    ops.post(f"/api/v1/launch/bookings/{bid}/verify")
    body = {"kind": "funding", "amount_paise": 600_000, "reference": "NEFT-1"}
    assert ops.post(ledger, json=body).status_code == 201
    invoice = _invoice(s).json()
    assert _action(s, invoice, "issue").json()["status"] == "paid"
    back = {"kind": "refund", "amount_paise": 10_000, "reference": "NEFT-2"}
    assert ops.post(ledger, json=back).status_code == 201

    assert _error(_undo(ops, kind="received")) == (409, "paid_back")
    assert _undo(ops, kind="returned").status_code == 204
    assert _undo(ops, kind="received").status_code == 204
    after = ops.get(f"/api/v1/invoices/{invoice['id']}").json()
    assert (after["status"], after["paid_at"]) == ("issued", None)
    assert ops.get(ledger).json() == []
    assert ops.post(ledger, json=body).status_code == 201  # the right one pays it again
    assert ops.get(f"/api/v1/invoices/{invoice['id']}").json()["status"] == "paid"
    assert len(_told(db, s["owner"])) == 2


def test_undoing_an_invoice_that_was_marked_paid(
    db: Session,
    make_user: MakeUser,
    client_for: ClientFor,
    gateway: FakeRazorpay,  # noqa: F811
) -> None:
    w = offer_world(db, make_user)
    ops, owner = client_for(make_user(Role.admin)), client_for(w.owner)
    invoice = _fee_invoice(db, w, ops)
    paid = f"/api/v1/admin/invoices/{invoice['id']}/mark-paid"
    assert ops.post(paid).status_code == 200
    assert _undo(ops).status_code == 204
    assert ops.get(f"/api/v1/invoices/{invoice['id']}").json()["status"] == "issued"
    assert _error(ops.post(f"{MONEY}/invoice/{invoice['id']}/undo", json=OOPS))[0] == 404
    # Money that really arrived at Razorpay stays on the books.
    assert owner.post(f"/api/v1/invoices/{invoice['id']}/pay").status_code == 200
    gateway.pay(_payment(db).link_id)
    assert _webhook(client_for(None), _payment(db).link_id) == 200
    assert _error(_undo(ops)) == (409, "paid_online")
    assert owner.post(f"{MONEY}/invoice/{invoice['id']}/undo", json=OOPS).status_code == 403


def test_money_from_brands_counts_in_the_numbers(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    s = _setup(db, make_user, client_for, pages=1)
    ledger = f"/api/v1/launch/campaigns/{s['cid']}/ledger"
    body = {"kind": "funding", "amount_paise": 600_000, "reference": "NEFT-1"}
    assert s["ops"].post(ledger, json=body).status_code == 201
    _advance(s, timedelta(days=8))
    figures = {
        days: {
            f["key"]: (f["now"], f["before"])
            for f in s["ops"].get("/api/v1/admin/insights", params={"days": days}).json()["figures"]
        }
        for days in (7, 30)
    }
    assert figures[7]["received"] == (0, 600_000)
    assert figures[30]["received"] == (600_000, 0)
