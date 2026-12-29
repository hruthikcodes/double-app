"""WhatsApp Cloud API (Meta): sends updates with an approved template, and reads replies.

Off until every WHATSAPP_* setting in backend/.env has a value. WhatsApp only allows pre-approved
templates outside a conversation; free text is allowed for 24 hours after someone writes to us.
Setting it up, including the template's exact text: docs/CONNECTIONS.md.
"""

import hashlib
import hmac
import logging
import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import httpx

from app.core.config import get_settings
from app.core.errors import DeliveryError

log = logging.getLogger("double.whatsapp")

GRAPH_URL = "https://graph.facebook.com/v27.0"
TIMEOUT_SECONDS = 10
MAX_PARAMETER = 300
MAX_ADDRESS = 64  # the column's length

# Errors about our account, token or template: nobody's message would get through. Everything else
# (not on WhatsApp, blocked us…) is about one person.
_ACCOUNT_ERRORS = frozenset({0, 3, 4, 10, 190, 368, 80007, 130429, 131031, 131042})


def _account_error(code: int | None, status: int) -> bool:
    if code is None or status >= 500:
        return True
    return code in _ACCOUNT_ERRORS or 200 <= code < 300 or 132_000 <= code < 134_000


@dataclass(frozen=True)
class Incoming:
    sender: str  # "+919876543210", or Meta's user id for people who hide their number
    text: str


def enabled() -> bool:
    s = get_settings()
    return all(
        (
            s.whatsapp_number,
            s.whatsapp_phone_number_id,
            s.whatsapp_token,
            s.whatsapp_app_secret,
            s.whatsapp_verify_token,
        )
    )


def chat_link(text: str) -> str:
    """Opens WhatsApp with a message to us, ready to send."""
    number = re.sub(r"\D", "", get_settings().whatsapp_number)
    return f"https://wa.me/{number}?text={quote(text, safe='')}"


def send_update(address: str, name: str, text: str, path: str) -> None:
    """The template: "Hi {name}, … {text}. …", with a button to `path` on our site."""
    s = get_settings()
    button = {
        "type": "button",
        "sub_type": "url",
        "index": "0",
        "parameters": [_parameter(quote(path.lstrip("/")))],
    }
    _post(
        address,
        {
            "type": "template",
            "template": {
                "name": s.whatsapp_template,
                "language": {"code": s.whatsapp_language},
                "components": [
                    {"type": "body", "parameters": [_parameter(name), _parameter(text)]},
                    button,
                ],
            },
        },
    )


def reply_quietly(address: str, text: str) -> None:
    """An answer to someone who just wrote to us; a failure is only logged."""
    try:
        _post(address, {"type": "text", "text": {"preview_url": False, "body": text}})
    except DeliveryError as exc:
        log.warning("WhatsApp reply failed: %s", exc)


def _parameter(value: str) -> dict[str, str]:
    return {"type": "text", "text": " ".join(value.split())[:MAX_PARAMETER] or "-"}


def _post(address: str, content: dict[str, Any]) -> None:
    s = get_settings()
    recipient = {"to": address} if address.startswith("+") else {"recipient": address}
    try:
        res = httpx.post(
            f"{GRAPH_URL}/{s.whatsapp_phone_number_id}/messages",
            headers={"Authorization": f"Bearer {s.whatsapp_token}"},
            json={"messaging_product": "whatsapp", "recipient_type": "individual"}
            | recipient
            | content,
            timeout=TIMEOUT_SECONDS,
        )
    except httpx.HTTPError as exc:
        raise DeliveryError(f"{type(exc).__name__}: {exc}", everyone=True) from exc
    if res.is_success:
        return
    try:
        error = res.json()["error"]
        code, message = int(error["code"]), str(error.get("message", ""))
    except (ValueError, KeyError, TypeError):
        code, message = None, "unexpected answer"
    raise DeliveryError(
        f"WhatsApp error {code or res.status_code}: {message}",
        everyone=_account_error(code, res.status_code),
    )


def valid_signature(raw_body: bytes, header: str | None) -> bool:
    """Meta signs each webhook with our app secret, in `X-Hub-Signature-256`."""
    secret = get_settings().whatsapp_app_secret.encode()
    expected = "sha256=" + hmac.new(secret, raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), (header or "").encode())


def incoming(payload: dict[str, Any]) -> Iterator[Incoming]:
    """The text messages and button taps in a webhook that were sent to our number."""
    ours = get_settings().whatsapp_phone_number_id
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            if (value.get("metadata") or {}).get("phone_number_id") != ours:
                continue
            for message in value.get("messages") or []:
                number, user_id = message.get("from"), message.get("from_user_id")
                text = (message.get("text") or {}).get("body") or (message.get("button") or {}).get(
                    "text"
                )
                sender = f"+{str(number).lstrip('+')}" if number else user_id
                if sender and text and len(str(sender)) <= MAX_ADDRESS:
                    yield Incoming(sender=str(sender), text=str(text))
