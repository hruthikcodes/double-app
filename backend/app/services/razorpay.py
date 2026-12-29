"""Razorpay payment links: a payment page on Razorpay's site, so card and bank details never touch
our server.

Off until every RAZORPAY_* setting in backend/.env has a value (docs/CONNECTIONS.md). Test keys move
no real money, so with them only admins can make a payment, and it changes nothing.
"""

import hashlib
import hmac
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.errors import AppError

log = logging.getLogger("double.razorpay")

API_URL = "https://api.razorpay.com/v1"
TIMEOUT_SECONDS = 10

# Why the last call failed, for Admin → Settings → Connections. None once one works again.
last_problem: str | None = None


@dataclass(frozen=True)
class Link:
    id: str
    url: str
    status: str  # created, paid, cancelled, expired (partially_paid is switched off)
    reference: str
    currency: str
    paid_paise: int
    payment_id: str | None
    method: str | None  # upi, card, netbanking…


def enabled() -> bool:
    s = get_settings()
    return all((s.razorpay_key_id, s.razorpay_key_secret, s.razorpay_webhook_secret))


def is_test() -> bool:
    return get_settings().razorpay_key_id.startswith("rzp_test_")


def takes_payments() -> bool:
    """Whether brands can pay online."""
    return enabled() and not is_test()


def create_link(
    *,
    reference: str,
    amount_paise: int,
    description: str,
    name: str,
    email: str,
    phone: str | None,
    return_to: str,
    expires_at: datetime,
) -> Link:
    customer = {"name": name, "email": email} | ({"contact": f"+91{phone}"} if phone else {})
    return _link(
        _call(
            "POST",
            "/payment_links/",
            {
                "amount": amount_paise,
                "currency": "INR",
                "accept_partial": False,
                "description": description,
                "reference_id": reference,
                "customer": customer,
                "notify": {"sms": False, "email": False},  # they're on our site right now
                "reminder_enable": False,
                "expire_by": int(expires_at.timestamp()),
                "callback_url": return_to,
                "callback_method": "get",
            },
        )
    )


def fetch_link(link_id: str) -> Link:
    return _link(_call("GET", f"/payment_links/{link_id}"))


def cancel_link(link_id: str) -> Link:
    return _link(_call("POST", f"/payment_links/{link_id}/cancel"))


def valid_signature(raw_body: bytes, header: str | None) -> bool:
    secret = get_settings().razorpay_webhook_secret.encode()
    expected = hmac.new(secret, raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), (header or "").encode())


def link_in(event: dict[str, Any]) -> str | None:
    """Which payment link a webhook is about."""
    try:
        return str(event["payload"]["payment_link"]["entity"]["id"])
    except (KeyError, TypeError):
        return None


def _failed(problem: str) -> AppError:
    global last_problem
    last_problem = problem
    log.error("Razorpay: %s", problem)
    return AppError(
        502,
        "payment_service_down",
        "Online payment isn't working right now. Try again in a few minutes, or pay by bank "
        "transfer or UPI.",
    )


def _call(method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    global last_problem
    s = get_settings()
    try:
        res = httpx.request(
            method,
            API_URL + path,
            auth=(s.razorpay_key_id, s.razorpay_key_secret),
            json=body,
            timeout=TIMEOUT_SECONDS,
        )
        data = res.json()
    except httpx.HTTPError as exc:
        raise _failed(f"{type(exc).__name__}: {exc}") from exc
    except ValueError as exc:
        raise _failed(f"unexpected answer ({res.status_code})") from exc
    if not res.is_success or not isinstance(data, dict):
        error = data.get("error") if isinstance(data, dict) else None
        reason = error.get("description") if isinstance(error, dict) else None
        raise _failed(f"error {res.status_code}: {reason or 'no reason given'}"[:300])
    last_problem = None
    return data


def _link(data: dict[str, Any]) -> Link:
    try:
        payments = [p for p in data.get("payments") or [] if isinstance(p, dict)]
        paid = next((p for p in payments if p.get("status") == "captured"), {})
        return Link(
            id=str(data["id"]),
            url=str(data["short_url"]),
            status=str(data["status"]),
            reference=str(data.get("reference_id") or ""),
            currency=str(data.get("currency") or ""),
            paid_paise=int(data.get("amount_paid") or 0),
            payment_id=paid.get("payment_id"),
            method=paid.get("method"),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise _failed(f"unexpected answer: {type(exc).__name__} {exc}") from exc
