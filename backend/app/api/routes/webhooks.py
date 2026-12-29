"""Messages from other services. Each one is signed; anything unsigned is refused."""

import json
import logging
from secrets import compare_digest
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Form, Query, Request
from fastapi.responses import PlainTextResponse

from app.api.deps import DbSession
from app.core.config import get_settings
from app.core.errors import AppError, forbidden, not_found
from app.services import (
    instagram,
    instagram_accounts,
    payments,
    razorpay,
    updates,
    whatsapp,
)

log = logging.getLogger("double.webhooks")
router = APIRouter(prefix="/webhooks", tags=["webhooks"])

MAX_BODY_BYTES = 3 * 1024 * 1024  # what Meta says a webhook can hold


async def raw_body(request: Request) -> bytes:
    """The exact bytes that were signed (parsing and writing JSON again would change them)."""
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BODY_BYTES:
            raise AppError(413, "too_large", "Too large.")
    return bytes(body)


RawBody = Annotated[bytes, Depends(raw_body)]


def _json(body: bytes) -> dict:
    try:
        payload = json.loads(body)
    except ValueError:
        payload = None
    if not isinstance(payload, dict):
        raise AppError(400, "bad_request", "Expected a JSON object.")
    return payload


@router.get("/whatsapp", include_in_schema=False)
def verify_whatsapp(
    mode: Annotated[str, Query(alias="hub.mode")] = "",
    token: Annotated[str, Query(alias="hub.verify_token")] = "",
    challenge: Annotated[str, Query(alias="hub.challenge", max_length=200)] = "",
) -> PlainTextResponse:
    """Meta calls this once, when the webhook address is saved in its dashboard."""
    if not whatsapp.enabled():
        raise not_found("Page")
    expected = get_settings().whatsapp_verify_token
    if mode != "subscribe" or not compare_digest(token.encode(), expected.encode()):
        raise forbidden("Wrong verify token.")
    return PlainTextResponse(challenge)


@router.post("/whatsapp", include_in_schema=False)
def receive_whatsapp(
    request: Request, body: RawBody, db: DbSession, background: BackgroundTasks
) -> dict[str, bool]:
    if not whatsapp.enabled():
        raise not_found("Page")
    if not whatsapp.valid_signature(body, request.headers.get("x-hub-signature-256")):
        raise forbidden("Wrong signature.")
    for message in whatsapp.incoming(_json(body)):
        reply = updates.handle_whatsapp(db, message)
        db.commit()
        if reply:
            background.add_task(whatsapp.reply_quietly, message.sender, reply)
    return {"ok": True}


@router.post("/razorpay", include_in_schema=False)
def receive_razorpay(
    request: Request, body: RawBody, background: BackgroundTasks
) -> dict[str, bool]:
    if not razorpay.enabled():
        raise not_found("Page")
    if not razorpay.valid_signature(body, request.headers.get("x-razorpay-signature")):
        raise forbidden("Wrong signature.")
    if link_id := razorpay.link_in(_json(body)):
        background.add_task(payments.sync_link, link_id)  # they want an answer within 5 seconds
    return {"ok": True}


def _meta_user(signed_request: str) -> str:
    if not instagram.enabled():
        raise not_found("Page")
    data = instagram.read_signed_request(signed_request)
    if data is None or not data.get("user_id"):
        raise forbidden("Wrong signature.")
    return str(data["user_id"])


SignedRequest = Annotated[str, Form(max_length=10_000)]


@router.post("/instagram/removed", include_in_schema=False)
def instagram_removed(signed_request: SignedRequest, db: DbSession) -> dict[str, bool]:
    """Someone removed NextBanyan in their Instagram settings."""
    instagram_accounts.forget(db, _meta_user(signed_request), erase=False)
    db.commit()
    return {"ok": True}


@router.post("/instagram/delete-data", include_in_schema=False)
def instagram_delete_data(signed_request: SignedRequest, db: DbSession) -> dict[str, str]:
    """Someone asked Meta to have their data deleted. Meta shows them this address and code."""
    code = instagram_accounts.forget(db, _meta_user(signed_request), erase=True)
    db.commit()
    return {"url": updates.site_url(f"/data-deletion?code={code}"), "confirmation_code": code}
