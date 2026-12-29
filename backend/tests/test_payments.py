"""Online payments: money is booked once, only when Razorpay itself says it was paid."""

import hashlib
import hmac
import json
from datetime import timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.config import get_settings
from app.models import LaunchLedgerEntry, Notification, OnlinePayment
from app.models.enums import RedemptionStatus, Role
from app.services import payments, razorpay
from tests.conftest import ClientFor, MakeUser, login_as
from tests.factories import make_redemption
from tests.scenario import World, offer_world
from tests.test_launch_bookings import _setup, _to_published
from tests.test_launch_invoices import _action, _at_once, _invoice

SECRET = "webhook-secret"


class FakeRazorpay:
    """Answers like Razorpay's documentation says."""

    def __init__(self) -> None:
        self.links: dict[str, dict[str, Any]] = {}
        self.sent: list[dict[str, Any]] = []
        self.down = False

    def request(
        self, method: str, url: str, *, auth: tuple[str, str], json: Any, timeout: float
    ) -> httpx.Response:
        assert url.startswith("https://api.razorpay.com/v1/payment_links/")
        assert auth[1] == "key-secret" and timeout <= 10
        if self.down:
            raise httpx.ConnectTimeout("timed out")
        parts = url.removeprefix("https://api.razorpay.com/v1/payment_links/").split("/")
        if method == "POST" and parts == [""]:
            link_id = f"plink_{len(self.links) + 1}"
            self.sent.append(json)
            self.links[link_id] = {
                "id": link_id,
                "short_url": f"https://rzp.io/i/{link_id}",
                "status": "created",
                "reference_id": json["reference_id"],
                "currency": json["currency"],
                "amount": json["amount"],
                "amount_paid": 0,
                "payments": None,
            }
            return httpx.Response(200, json=self.links[link_id])
        link = self.links[parts[0]]
        if parts[1:] == ["cancel"]:
            if link["status"] != "created":
                error = {"code": "BAD_REQUEST_ERROR", "description": "not in created state"}
                return httpx.Response(400, json={"error": error})
            link["status"] = "cancelled"
        return httpx.Response(200, json=link)

    def pay(self, link_id: str) -> None:
        link = self.links[link_id]
        paid = {"payment_id": f"pay_{link_id}", "status": "captured", "method": "upi"}
        link |= {
            "status": "paid",
            "amount_paid": link["amount"],
            "payments": [{"payment_id": "pay_failed", "status": "failed"}, paid],
        }


@pytest.fixture
def gateway(monkeypatch: pytest.MonkeyPatch) -> FakeRazorpay:
    fake = FakeRazorpay()
    monkeypatch.setattr(httpx, "request", fake.request)
    monkeypatch.setattr(razorpay, "last_problem", None)
    for name, value in {
        "razorpay_key_id": "rzp_live_1",
        "razorpay_key_secret": "key-secret",
        "razorpay_webhook_secret": SECRET,
    }.items():
        monkeypatch.setattr(get_settings(), name, value)
    return fake


def _fee_invoice(db: Session, w: World, ops: Any) -> dict[str, Any]:
    make_redemption(
        db, w.deal, w.branch, w.staff, status=RedemptionStatus.verified, double_fee_paise=3000
    )
    body = {"business_id": str(w.business.id), "period": clock.period_of(clock.now())}
    invoice = ops.post("/api/v1/admin/invoices", json=body).json()
    return ops.post(f"/api/v1/admin/invoices/{invoice['id']}/issue").json()


def _webhook(client: Any, link_id: str, secret: str = SECRET) -> int:
    event = {"event": "payment_link.paid", "payload": {"payment_link": {"entity": {"id": link_id}}}}
    body = json.dumps(event).encode()
    signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return client.post(
        "/api/v1/webhooks/razorpay", content=body, headers={"X-Razorpay-Signature": signature}
    ).status_code


def _payment(db: Session) -> OnlinePayment:
    db.expire_all()
    payment = db.scalar(select(OnlinePayment).order_by(OnlinePayment.created_at.desc()).limit(1))
    assert payment is not None
    return payment


def _error(res: httpx.Response) -> tuple[int, str]:
    return res.status_code, res.json()["error"]["code"]


def test_an_invoice_is_paid_online_once(
    db: Session, make_user: MakeUser, client_for: ClientFor, gateway: FakeRazorpay
) -> None:
    ops = client_for(make_user(Role.admin))
    w = offer_world(db, make_user)
    w.owner.phone = "9876543210"
    db.commit()
    owner = client_for(w.owner)
    invoice = _fee_invoice(db, w, ops)
    pay = f"/api/v1/invoices/{invoice['id']}/pay"
    assert owner.get(f"/api/v1/invoices/{invoice['id']}").json()["can_pay_online"] is True

    # Only the business it's for can pay it, and we decide the amount.
    assert client_for(make_user(Role.business_owner)).post(pay).status_code == 403
    assert client_for(w.influencer_user).post(pay).status_code == 403
    res = owner.post(pay)
    assert res.json() == {"url": "https://rzp.io/i/plink_1"}
    payment = _payment(db)
    sent = gateway.sent[0]
    assert (sent["amount"], sent["currency"], sent["accept_partial"]) == (3000, "INR", False)
    assert sent["reference_id"] == payment.id.hex
    assert sent["customer"]["contact"] == "+919876543210"
    assert sent["callback_url"].endswith(f"/payments/{payment.id}")
    assert owner.post(pay).json() == res.json() and len(gateway.sent) == 1  # a second click

    # Coming back proves nothing: until Razorpay says it's paid, it isn't.
    check = f"/api/v1/payments/{payment.id}/check"
    out = owner.post(check + "?razorpay_payment_link_status=paid").json()
    assert (out["status"], out["page_url"]) == ("open", "https://rzp.io/i/plink_1")
    assert client_for(make_user(Role.business_owner)).post(check).status_code == 403

    gateway.pay("plink_1")
    out = owner.post(check).json()
    assert (out["status"], out["is_refund_due"], out["page_url"]) == ("paid", False, None)
    assert owner.get(f"/api/v1/invoices/{invoice['id']}").json()["status"] == "paid"
    assert _webhook(owner, "plink_1") == 200 and owner.post(check).json()["status"] == "paid"
    assert _payment(db).payment_id == "pay_plink_1"
    told = db.scalars(select(Notification.title).where(Notification.type == "invoice_paid")).all()
    assert told == ["NextBanyan received ₹30"]
    assert _error(owner.post(pay)) == (409, "nothing_due")


def test_an_advance_goes_on_the_campaign_and_pays_its_invoices(
    db: Session, make_user: MakeUser, client_for: ClientFor, gateway: FakeRazorpay
) -> None:
    s = _setup(db, make_user, client_for)
    campaign, pay = (f"/api/v1/launch/campaigns/{s['cid']}{end}" for end in ("", "/pay"))
    limit = s["brand"].get(campaign).json()["payable_online_paise"]
    assert limit == s["brand"].get(campaign).json()["plan"]["total_paise"] > 0
    assert _error(s["brand"].post(pay, json={"amount_paise": limit + 1})) == (409, "too_much")
    assert s["pages"][0].post(pay, json={"amount_paise": 5000}).status_code == 403

    # Changing the amount replaces the page, so an old one can't be paid by mistake.
    assert s["brand"].post(pay, json={"amount_paise": 100_000}).status_code == 200
    assert s["brand"].post(pay, json={"amount_paise": limit}).status_code == 200
    assert gateway.links["plink_1"]["status"] == "cancelled"

    # The webhook and the person coming back arrive at the same moment: booked once.
    gateway.pay("plink_2")
    check = f"/api/v1/payments/{_payment(db).id}/check"
    statuses = _at_once(
        lambda: _webhook_response(client_for(None), "plink_2"), lambda: s["brand"].post(check)
    )
    assert statuses == [200, 200]
    [entry] = db.scalars(select(LaunchLedgerEntry)).all()
    assert (entry.amount_paise, entry.reference) == (limit, "pay_plink_2")
    detail = s["brand"].get(campaign).json()
    assert (detail["payable_online_paise"], detail["spend"]["funded_paise"]) == (0, limit)

    # The advance covers the invoice that comes later.
    bid = _to_published(db, s)
    s["ops"].post(f"/api/v1/launch/bookings/{bid}/verify")
    assert _action(s, _invoice(s).json(), "issue").json()["status"] == "paid"


def _webhook_response(client: Any, link_id: str) -> Any:
    class Answer:
        status_code = _webhook(client, link_id)

    return Answer


def test_webhooks_must_be_signed_and_a_lost_one_is_caught_up(
    db: Session, make_user: MakeUser, client_for: ClientFor, gateway: FakeRazorpay
) -> None:
    ops = client_for(make_user(Role.admin))
    w = offer_world(db, make_user)
    invoice = _fee_invoice(db, w, ops)
    owner = client_for(w.owner)
    owner.post(f"/api/v1/invoices/{invoice['id']}/pay")
    gateway.pay("plink_1")
    anyone = client_for(None)
    assert _webhook(anyone, "plink_1", secret="guessed") == 403
    assert anyone.post("/api/v1/webhooks/razorpay", content=b"{}").status_code == 403
    assert _webhook(anyone, "plink_unknown") == 200
    assert _payment(db).status == "open"

    gateway.down = True  # nobody came back, and our answer to the webhook found Razorpay down
    assert _webhook(anyone, "plink_1") == 200
    assert payments.check_open(db, clock.now()) == 0
    gateway.down = False
    clock.advance(timedelta(hours=3))
    assert payments.check_open(db, clock.now()) == 1
    assert _payment(db).status == "paid"
    login_as(owner, w.owner)
    assert owner.get(f"/api/v1/invoices/{invoice['id']}").json()["status"] == "paid"


def test_money_for_an_invoice_already_paid_is_reported_not_booked(
    db: Session, make_user: MakeUser, client_for: ClientFor, gateway: FakeRazorpay
) -> None:
    ops = client_for(make_user(Role.admin))
    w = offer_world(db, make_user)
    invoice = _fee_invoice(db, w, ops)
    owner = client_for(w.owner)
    owner.post(f"/api/v1/invoices/{invoice['id']}/pay")
    ops.post(f"/api/v1/admin/invoices/{invoice['id']}/mark-paid")  # they had paid by UPI as well
    gateway.pay("plink_1")
    out = owner.post(f"/api/v1/payments/{_payment(db).id}/check").json()
    assert (out["status"], out["is_refund_due"]) == ("paid", True)
    note = db.scalar(select(Notification).where(Notification.type == "payment_problem"))
    assert note is not None and "already paid" in note.body and "pay_plink_1" in note.body


def test_an_expired_page_is_replaced_and_a_failure_is_explained(
    db: Session, make_user: MakeUser, client_for: ClientFor, gateway: FakeRazorpay
) -> None:
    admin = make_user(Role.admin)
    ops = client_for(admin)
    w = offer_world(db, make_user)
    invoice = _fee_invoice(db, w, ops)
    owner = client_for(w.owner)
    pay = f"/api/v1/invoices/{invoice['id']}/pay"
    gateway.down = True
    assert _error(owner.post(pay)) == (502, "payment_service_down")
    [connection] = [
        c for c in ops.get("/api/v1/admin/connections").json() if c["key"] == "razorpay"
    ]
    assert connection["is_on"] and "ConnectTimeout" in connection["problem"]
    gateway.down = False

    owner.post(pay)
    clock.advance(timedelta(hours=2))
    login_as(owner, w.owner)
    gateway.links["plink_1"]["status"] = "expired"
    assert owner.post(pay).json() == {"url": "https://rzp.io/i/plink_2"}
    assert razorpay.last_problem is None


def test_nobody_can_pay_with_test_keys_or_without_keys(
    db: Session,
    make_user: MakeUser,
    client_for: ClientFor,
    gateway: FakeRazorpay,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ops = client_for(make_user(Role.admin))
    w = offer_world(db, make_user)
    invoice = _fee_invoice(db, w, ops)
    owner = client_for(w.owner)
    pay, test = f"/api/v1/invoices/{invoice['id']}/pay", "/api/v1/admin/connections/razorpay/test"
    assert _error(ops.post(test)) == (409, "not_test_mode")

    # With test keys a brand can't pay, or it would settle real invoices with pretend money.
    monkeypatch.setattr(get_settings(), "razorpay_key_id", "rzp_test_1")
    assert owner.get(f"/api/v1/invoices/{invoice['id']}").json()["can_pay_online"] is False
    assert _error(owner.post(pay)) == (409, "online_payment_off")
    assert owner.post(test).status_code == 403
    assert ops.post(test).json() == {"url": "https://rzp.io/i/plink_1"}
    gateway.pay("plink_1")
    out = ops.post(f"/api/v1/payments/{_payment(db).id}/check").json()
    assert (out["status"], out["is_test"]) == ("paid", True)
    assert db.scalar(select(LaunchLedgerEntry.id)) is None

    monkeypatch.setattr(get_settings(), "razorpay_key_secret", "")
    assert _error(owner.post(pay)) == (409, "online_payment_off")
    assert _webhook(owner, "plink_1") == 404
