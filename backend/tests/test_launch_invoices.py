"""Launch Campaign invoices: finished work is charged once, the fee always adds up, and invoices are
paid from the campaign's recorded payments. Also: two people acting at the same moment."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import clock
from app.models import LaunchBooking, LaunchLedgerEntry
from app.models.enums import BOOKING_LIVE, BookingStatus, Role
from app.services import platform_settings
from tests.conftest import ClientFor, MakeUser
from tests.test_launch_bookings import _advance, _setup, _to_published, _types


def _invoice(s: dict[str, Any], **extra: Any) -> Any:
    return s["ops"].post("/api/v1/admin/invoices", json={"launch_campaign_id": s["cid"]} | extra)


def _action(s: dict[str, Any], invoice: dict[str, Any], action: str) -> Any:
    return s["ops"].post(f"/api/v1/admin/invoices/{invoice['id']}/{action}")


def _pay(s: dict[str, Any], paise: int, kind: str = "funding") -> Any:
    body = {"kind": kind, "amount_paise": paise, "reference": f"NEFT {paise}"}
    return s["ops"].post(f"/api/v1/launch/campaigns/{s['cid']}/ledger", json=body)


def _spend(s: dict[str, Any]) -> dict[str, int]:
    return s["brand"].get(f"/api/v1/launch/campaigns/{s['cid']}").json()["spend"]


def _at_once(*calls: Callable[[], Any]) -> list[int]:
    """Send the requests at the same moment; returns their status codes, lowest first."""
    with ThreadPoolExecutor(len(calls)) as pool:
        return sorted(f.result().status_code for f in [pool.submit(call) for call in calls])


def test_finished_work_is_invoiced_once_and_paid_from_the_campaign(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    s = _setup(db, make_user, client_for, bonus_threshold=1, bonus_metric="conversions")
    res = _invoice(s)
    assert (res.status_code, res.json()["error"]["code"]) == (422, "nothing_to_invoice")

    bid = _to_published(db, s)
    assert _invoice(s).status_code == 422  # posted, but not verified yet
    s["ops"].post(f"/api/v1/launch/bookings/{bid}/verify")
    assert _spend(s)["uninvoiced_paise"] == 437_500

    # ₹3,500 for the post; NextBanyan's 20% of the total is ₹875.
    res = _invoice(s)
    assert res.status_code == 201, res.text
    first = res.json()
    assert (first["kind"], first["launch_campaign_title"]) == (
        "launch",
        "Telugu film · Opening weekend",
    )
    assert [(ln["kind"], ln["quantity"], ln["amount_paise"]) for ln in first["launch_lines"]] == [
        ("work", 1, 350_000),
        ("fee", None, 87_500),
    ]
    assert first["launch_lines"][0]["description"] == "Meme pages: verified posts"
    assert first["total_paise"] == 437_500 and first["line_items"] == []
    assert _invoice(s).status_code == 422  # nothing new
    assert s["brand"].get(f"/api/v1/invoices/{first['id']}").status_code == 403  # still a draft

    first = _action(s, first, "issue").json()
    assert first["number"].startswith("NXB-") and first["status"] == "issued"
    assert first["amount_due_paise"] == 437_500
    assert "invoice_issued" in _types(db, s["owner"].id)

    # It isn't marked paid by hand: the payments recorded on the campaign cover it.
    res = _action(s, first, "mark-paid")
    assert (res.status_code, res.json()["error"]["code"]) == (409, "paid_from_campaign")
    assert _pay(s, 300_000).status_code == 201
    seen = s["brand"].get(f"/api/v1/invoices/{first['id']}").json()
    assert (seen["status"], seen["amount_due_paise"]) == ("issued", 137_500)
    _pay(s, 137_500)
    seen = s["brand"].get(f"/api/v1/invoices/{first['id']}").json()
    assert (seen["status"], seen["amount_due_paise"]) == ("paid", 0)

    # The bonus comes later, on a second invoice; together they equal what the campaign owes.
    s["brand"].post(f"/api/v1/launch/bookings/{bid}/conversions", json={"conversions": 1})
    second = _invoice(s).json()
    assert [(ln["kind"], ln["amount_paise"]) for ln in second["launch_lines"]] == [
        ("bonus", 50_000),
        ("fee", 12_500),
    ]
    spend = _spend(s)
    assert first["total_paise"] + second["total_paise"] == spend["earned_total_paise"] == 500_000
    assert (spend["invoiced_paise"], spend["uninvoiced_paise"]) == (500_000, 0)

    # Voiding gives the work back; its replacement is paid at once from the money already received.
    assert _action(s, first, "void").json()["status"] == "void"
    assert _spend(s)["uninvoiced_paise"] == 437_500
    again = _action(s, _invoice(s).json(), "issue").json()
    assert (again["status"], again["total_paise"]) == ("paid", 437_500)

    url = f"/api/v1/invoices?launch_campaign_id={s['cid']}"
    assert s["brand"].get(url).json()["total"] == 2  # not the draft
    assert s["ops"].get(f"/api/v1/admin{url[7:]}").json()["total"] == 3
    other = client_for(make_user(Role.business_owner))
    assert other.get(f"/api/v1/invoices/{first['id']}").status_code == 403


def test_tax_is_charged_and_never_refunded_by_mistake(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    s = _setup(db, make_user, client_for, bonus_paise=0, bonus_metric="none", bonus_threshold=None)
    platform_settings.update(db, {"invoice_tax_bps": 1800}, s["admin"].id)
    bid = _to_published(db, s)
    s["ops"].post(f"/api/v1/launch/bookings/{bid}/verify")
    _pay(s, 600_000)

    # Owed ₹4,375 + 18% tax ₹787.50, so ₹837.50 of the ₹6,000 is spare — invoice or not.
    assert (_spend(s)["tax_paise"], _spend(s)["balance_paise"]) == (78_750, 83_750)
    res = _pay(s, 83_751, "refund")
    assert (res.status_code, res.json()["error"]["code"]) == (409, "refund_too_large")

    s["brand"].post(f"/api/v1/launch/campaigns/{s['cid']}/complete")
    types = _types(db, s["admin"].id)
    assert "launch_invoice_due" in types and "launch_refund_due" in types
    queue = s["ops"].get("/api/v1/admin/launch/queue").json()
    assert [(i["campaign_id"], i["amount_paise"]) for i in queue["invoices_due"]] == [
        (s["cid"], 437_500)
    ]

    invoice = _action(s, _invoice(s).json(), "issue").json()
    assert (invoice["tax_paise"], invoice["total_paise"], invoice["status"]) == (
        78_750,
        516_250,
        "paid",
    )
    assert _spend(s)["balance_paise"] == 83_750
    assert _pay(s, 83_750, "refund").status_code == 201
    assert _spend(s)["balance_paise"] == 0
    assert s["ops"].get("/api/v1/admin/launch/queue").json()["invoices_due"] == []


def test_invoice_scope(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    s = _setup(db, make_user, client_for)
    assert _invoice(s, period="2026-12").status_code == 422
    assert s["ops"].post("/api/v1/admin/invoices", json={"period": "2026-12"}).status_code == 422
    missing = {"launch_campaign_id": "00000000-0000-4000-8000-000000000000"}
    assert s["ops"].post("/api/v1/admin/invoices", json=missing).status_code == 404
    assert s["brand"].post("/api/v1/admin/invoices", json=missing).status_code == 403


def test_two_people_at_once(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    """The second request waits for the first and then sees what it did."""
    s = _setup(db, make_user, client_for, pages=4, pages_needed=1, bonus_threshold=1)
    ops2, brand2 = client_for(s["admin"]), client_for(s["owner"])
    cid, base = s["cid"], "/api/v1/launch"
    line = s["brand"].get(f"{base}/campaigns/{cid}").json()["lines"][0]["id"]

    # One slot, two people inviting different pages: one offer goes out.
    bid = s["pages"][0].get(f"{base}/bookings").json()["items"][0]["id"]
    s["brand"].post(f"{base}/bookings/{bid}/withdraw")
    url = f"{base}/campaigns/{cid}/lines/{line}/invites"
    picks = [{"influencer_ids": [str(p.id)]} for p in s["profiles"][1:3]]
    codes = _at_once(
        lambda: s["brand"].post(url, json=picks[0]), lambda: brand2.post(url, json=picks[1])
    )
    assert codes == [200, 200]
    live = select(func.count()).where(
        LaunchBooking.campaign_id == cid, LaunchBooking.status.in_(BOOKING_LIVE)
    )
    assert db.scalar(live) == 1

    # A double tap on Accept: one works, the other is told it's already accepted.
    booking = db.scalar(
        select(LaunchBooking).where(
            LaunchBooking.campaign_id == cid, LaunchBooking.status.in_(BOOKING_LIVE)
        )
    )
    assert booking is not None
    i = next(i for i, p in enumerate(s["profiles"]) if p.id == booking.influencer_id)
    page2 = client_for(s["users"][i])
    accept = f"{base}/bookings/{booking.id}/accept"
    assert _at_once(lambda: s["pages"][i].post(accept), lambda: page2.post(accept)) == [200, 409]

    # Two invoices for the same work: only one is created.
    booking.published_at = booking.delivery_verified_at = clock.now()
    booking.status = BookingStatus.verified
    db.commit()
    make = {"launch_campaign_id": cid}
    codes = _at_once(
        lambda: s["ops"].post("/api/v1/admin/invoices", json=make),
        lambda: ops2.post("/api/v1/admin/invoices", json=make),
    )
    assert codes == [201, 422]

    # Two refunds of the same spare money: only one goes through.
    _pay(s, 1_000_000)
    refund = {"kind": "refund", "amount_paise": 500_000, "reference": "NEFT 1"}
    ledger = f"{base}/campaigns/{cid}/ledger"
    codes = _at_once(
        lambda: s["ops"].post(ledger, json=refund), lambda: ops2.post(ledger, json=refund)
    )
    assert codes == [201, 409]
    refunds = select(func.count()).where(LaunchLedgerEntry.amount_paise == 500_000)
    assert db.scalar(refunds) == 1


def test_cancelling_reports_money_left_over(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    s = _setup(db, make_user, client_for)
    _pay(s, 1_000_000)
    _advance(s, timedelta(minutes=5))
    assert s["brand"].post(f"/api/v1/launch/campaigns/{s['cid']}/cancel").status_code == 200
    assert "launch_refund_due" in _types(db, s["admin"].id)
    queue = s["ops"].get("/api/v1/admin/launch/queue").json()
    assert (queue["funding"][0]["funded_paise"], queue["funding"][0]["owed_paise"]) == (
        1_000_000,
        0,
    )
