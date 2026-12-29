"""Email and WhatsApp updates. No message leaves the tests: the mail server and Meta's API are
replaced by stand-ins that check how they're used."""

import hashlib
import hmac
import json
import re
import smtplib
from collections.abc import Iterator
from datetime import timedelta
from email.message import EmailMessage
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import cli
from app.core import clock
from app.core.config import get_settings
from app.core.security import create_link_token
from app.jobs import deliver
from app.models import AuditLog, Notification, PasswordResetToken, UpdateChannel, User
from app.models.enums import ChannelKind, Role
from app.services import notifications
from tests.conftest import ClientFor, MakeUser

AUTH = "/api/v1/auth"
HOOK = "/api/v1/webhooks/whatsapp"
PHONE = "919876543210"


@pytest.fixture
def mail(monkeypatch: pytest.MonkeyPatch) -> list[EmailMessage]:
    """Turns email on. Returns what was sent; `server.refuse` makes it fail."""
    sent: list[EmailMessage] = []

    class Server:
        refuse: Exception | None = None

        def __init__(self, host: str, port: int, timeout: float) -> None:
            assert (host, port) == ("mail.test", 587)
            self.encrypted = False

        def __enter__(self) -> "Server":
            return self

        def __exit__(self, *_: object) -> None:
            pass

        def starttls(self, context: object) -> None:
            self.encrypted = True

        def login(self, user: str, password: str) -> None:
            assert self.encrypted and (user, password) == ("mailer", "mail-pass")

        def send_message(self, message: EmailMessage) -> None:
            assert self.encrypted
            if Server.refuse:
                raise Server.refuse
            sent.append(message)

    monkeypatch.setattr(smtplib, "SMTP", Server)
    s = get_settings()
    for name, value in {
        "smtp_host": "mail.test",
        "smtp_username": "mailer",
        "smtp_password": "mail-pass",
        "smtp_from": "NextBanyan <updates@nextbanyan.test>",
    }.items():
        monkeypatch.setattr(s, name, value)
    return sent


@pytest.fixture
def chat(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Turns WhatsApp on. Returns the requests sent to Meta."""
    sent: list[dict[str, Any]] = []

    def post(url: str, *, headers: dict, json: dict, timeout: float) -> httpx.Response:
        assert url == "https://graph.facebook.com/v27.0/1066/messages"
        assert headers == {"Authorization": "Bearer meta-token"}
        sent.append(json)
        return httpx.Response(200, json={"messages": [{"id": "wamid.1"}]})

    monkeypatch.setattr(httpx, "post", post)
    s = get_settings()
    for name, value in {
        "whatsapp_number": "+91 80000 00001",
        "whatsapp_phone_number_id": "1066",
        "whatsapp_token": "meta-token",
        "whatsapp_app_secret": "app-secret",
        "whatsapp_verify_token": "verify-me",
    }.items():
        monkeypatch.setattr(s, name, value)
    return sent


@pytest.fixture(autouse=True)
def _no_old_problems() -> Iterator[None]:
    yield
    deliver.problems.clear()


def _text(message: EmailMessage) -> str:
    part = message.get_body(("plain",))
    assert part is not None
    return part.get_content()


def _html(message: EmailMessage) -> str:
    part = message.get_body(("html",))
    assert part is not None
    return part.get_content()


def _token(message: EmailMessage) -> str:
    found = re.search(r"#token=(\S+)", _text(message))
    assert found
    return found.group(1)


def _confirmed(db: Session, user: User) -> User:
    user.email_verified_at = clock.now()
    db.add(UpdateChannel(user_id=user.id, kind=ChannelKind.email))
    db.commit()
    return user


def _notify(
    db: Session, user: User, title: str, body: str = "", type_: str = "launch_offer"
) -> None:
    notifications.notify(db, user.id, type_, title, body, "/app/offers/1")
    db.commit()


def _incoming(client: TestClient, text: str, sender: str = PHONE, **changes: Any) -> httpx.Response:
    body = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "metadata": {"phone_number_id": "1066"},
                            "messages": [{"from": sender, "type": "text", "text": {"body": text}}],
                        }
                        | changes,
                    }
                ]
            }
        ],
    }
    raw = json.dumps(body).encode()
    signature = hmac.new(b"app-secret", raw, hashlib.sha256).hexdigest()
    return client.post(HOOK, content=raw, headers={"X-Hub-Signature-256": f"sha256={signature}"})


def test_everything_is_off_until_set_up(
    db: Session,
    make_user: MakeUser,
    client_for: ClientFor,
    capsys: pytest.CaptureFixture[str],
) -> None:
    user, stranger = make_user(Role.influencer), client_for(None)
    me = client_for(user)
    assert not any(me.get(f"{AUTH}/me").json()["updates"].values())
    assert me.post(f"{AUTH}/me/confirm-email").json()["error"]["code"] == "email_off"
    assert me.post(f"{AUTH}/me/whatsapp").json()["error"]["code"] == "whatsapp_off"
    assert stranger.get(HOOK, params={"hub.mode": "subscribe"}).status_code == 404
    assert stranger.post(HOOK, content=b"{}").status_code == 404
    assert deliver.start() is None and deliver.run_once() == 0
    ops = client_for(make_user(Role.admin))
    assert [c["is_on"] for c in ops.get("/api/v1/admin/connections").json()] == [False, False]
    assert ops.post("/api/v1/admin/connections/email/test").status_code == 409

    # The team can still help someone who forgot their password, on the server.
    assert cli.main(["reset-link", "--email", user.email]) == 0
    token = capsys.readouterr().out.strip().partition("#token=")[2]
    done = stranger.post(
        f"{AUTH}/reset-password", json={"token": token, "new_password": "brand-new-pass"}
    )
    assert done.status_code == 204
    assert cli.main(["reset-link", "--email", "ghost@example.com"]) == 1


def test_confirming_an_email_address(
    db: Session, client: TestClient, client_for: ClientFor, mail: list[EmailMessage]
) -> None:
    signup = {
        "email": "asha@example.com",
        "password": "s3cret-pass",
        "full_name": "Asha",
        "role": "influencer",
    }
    me = client.post(f"{AUTH}/signup", json=signup).json()
    assert me["updates"]["email_available"] and not me["updates"]["email_confirmed"]
    [message] = mail
    assert message["To"] == "asha@example.com" and "Confirm" in message["Subject"]
    assert "http://testserver/confirm-email#token=" in _html(message)
    user = db.scalar(select(User))
    assert user is not None

    # Nothing is sent to an address nobody confirmed.
    _notify(db, user, "New offer")
    clock.advance(timedelta(minutes=1))
    assert deliver.run_once() == 0
    refused = client.patch(f"{AUTH}/me/updates", json={"email_on": True})
    assert refused.json()["error"]["code"] == "not_connected"

    # Only a link we signed, for this purpose and this address, works; for three days.
    stranger, token = client_for(None), _token(message)
    url = f"{AUTH}/confirm-email"
    bad = [token[:-3] + "abc", create_link_token("unsubscribe", str(user.id)), "x" * 40]
    bad.append(create_link_token("confirm_email", f"{user.id}:other"))
    assert [stranger.post(url, json={"token": t}).status_code for t in bad] == [400] * 4
    assert stranger.post(url, json={"token": token}).status_code == 204
    assert stranger.post(url, json={"token": token}).status_code == 204
    updated = client.get(f"{AUTH}/me").json()["updates"]
    assert updated["email_confirmed"] and updated["email_on"]
    assert "updates.email_confirmed" in set(db.scalars(select(AuditLog.action)))
    client.post(f"{AUTH}/me/confirm-email")
    assert len(mail) == 1  # nothing left to confirm
    clock.advance(timedelta(days=4))
    assert stranger.post(url, json={"token": token}).status_code == 400


def test_new_notifications_arrive_together(
    db: Session, make_user: MakeUser, client_for: ClientFor, mail: list[EmailMessage]
) -> None:
    user = _confirmed(db, make_user(Role.influencer))
    _notify(db, user, "New offer from <b>Sunrise</b>", "Book at https://evil.example/pay now")
    _notify(db, user, "Time to post")
    assert deliver.run_once() == 0  # more may follow within seconds
    clock.advance(timedelta(minutes=1))
    assert deliver.run_once() == 1
    [message] = mail
    assert message["Subject"] == "2 updates from NextBanyan"
    text, page = _text(message), _html(message)
    assert text.index("Time to post") < text.index("New offer")  # newest first
    assert "http://testserver/app/offers/1" in text and "<b>Sunrise</b>" not in page
    assert "evil.example" not in text + page

    # Not twice, not what was read in the app, and at most one email every ten minutes.
    clock.advance(timedelta(minutes=2))
    assert deliver.run_once() == 0
    _notify(db, user, "Read in the app")
    client_for(user).post("/api/v1/notifications/read", json={})
    _notify(db, user, "Draft approved: " + "x" * 200, "Post it tonight")
    clock.advance(timedelta(minutes=5))
    assert deliver.run_once() == 0
    clock.advance(timedelta(minutes=5))
    assert deliver.run_once() == 1
    assert mail[1]["Subject"].startswith("Draft approved: xxx") and "…" in mail[1]["Subject"]
    assert "Read in the app" not in _text(mail[1]) and "Post it tonight" in _text(mail[1])

    # One tap in the mail app turns them off; news from meanwhile isn't sent later.
    address = mail[1]["List-Unsubscribe"].strip("<>")
    assert mail[1]["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    stranger = client_for(None)
    assert stranger.post(address, data={"List-Unsubscribe": "One-Click"}).status_code == 204
    _notify(db, user, "While it was off")
    clock.advance(timedelta(hours=1))
    assert deliver.run_once() == 0
    me = client_for(user)
    assert not me.get(f"{AUTH}/me").json()["updates"]["email_on"]
    assert me.patch(f"{AUTH}/me/updates", json={"email_on": True}).json()["updates"]["email_on"]
    clock.advance(timedelta(minutes=1))
    assert deliver.run_once() == 0
    wrong = "/api/v1/public/unsubscribe?token=" + "x" * 20
    assert stranger.post(wrong).status_code == 400


def test_when_sending_fails(
    db: Session, make_user: MakeUser, client_for: ClientFor, mail: list[EmailMessage]
) -> None:
    server: Any = smtplib.SMTP
    first, second = (_confirmed(db, make_user(Role.influencer)) for _ in range(2))
    _notify(db, first, "One")
    _notify(db, second, "Two")
    clock.advance(timedelta(minutes=1))

    # The whole service is down: nobody is skipped, and the admin can see why.
    server.refuse = smtplib.SMTPAuthenticationError(535, b"Bad login")
    assert deliver.run_once() == 0
    ops = client_for(make_user(Role.admin))
    email = ops.get("/api/v1/admin/connections").json()[0]
    assert email["key"] == "email" and "Bad login" in email["problem"]
    failed = ops.post("/api/v1/admin/connections/email/test")
    assert failed.status_code == 502 and "Bad login" in failed.json()["error"]["message"]

    # One address is refused: only that person waits, longer each time.
    server.refuse = smtplib.SMTPRecipientsRefused({"a": (550, b"No such user")})
    assert deliver.run_once() == 0
    rows = db.scalars(select(UpdateChannel).execution_options(populate_existing=True)).all()
    assert [c.failures for c in rows] == [1, 1] and "550" in (rows[0].last_error or "")
    server.refuse = None
    assert deliver.run_once() == 0
    clock.advance(timedelta(minutes=2))
    assert deliver.run_once() == 2
    assert {m["To"] for m in mail} == {first.email, second.email}
    assert ops.get("/api/v1/admin/connections").json()[0]["problem"] is None
    assert ops.post("/api/v1/admin/connections/email/test").status_code == 200
    assert mail[-1]["Subject"] == "Email from NextBanyan works"


def test_password_reset_by_email(
    db: Session,
    make_user: MakeUser,
    client: TestClient,
    mail: list[EmailMessage],
    caplog: pytest.LogCaptureFixture,
) -> None:
    make_user(Role.admin)
    make_user(Role.influencer, email="forgetful@example.com")
    url = f"{AUTH}/forgot-password"
    first = client.post(url, json={"email": "forgetful@example.com"})
    ghost = client.post(url, json={"email": "ghost@example.com"})
    assert first.status_code == 202 and first.json() == ghost.json()
    [message] = mail
    token = _token(message)
    assert token not in caplog.text and db.scalar(select(Notification)) is None

    # Three an hour, so nobody can flood someone's inbox.
    for _ in range(4):
        client.post(url, json={"email": "forgetful@example.com"})
    assert len(mail) == 3 and len(db.scalars(select(PasswordResetToken)).all()) == 3
    done = client.post(
        f"{AUTH}/reset-password", json={"token": token, "new_password": "brand-new-pass"}
    )
    assert done.status_code == 204


def test_whatsapp(
    db: Session, make_user: MakeUser, client_for: ClientFor, chat: list[dict[str, Any]]
) -> None:
    user, meta = make_user(Role.influencer), client_for(None)
    me = client_for(user)

    # Meta checks our address once; after that every message must be signed.
    ask = {"hub.mode": "subscribe", "hub.verify_token": "verify-me", "hub.challenge": "1158"}
    assert meta.get(HOOK, params=ask).text == "1158"
    assert meta.get(HOOK, params=ask | {"hub.verify_token": "guess"}).status_code == 403
    forged = {"X-Hub-Signature-256": "sha256=" + "0" * 64}
    assert meta.post(HOOK, content=b"{}", headers=forged).status_code == 403
    assert meta.post(HOOK, content=b"{}").status_code == 403

    # The person sends us the code from their own number.
    link = urlsplit(me.post(f"{AUTH}/me/whatsapp").json()["url"])
    assert (link.netloc, link.path) == ("wa.me", "/918000000001")
    message = parse_qs(link.query)["text"][0]
    assert not me.get(f"{AUTH}/me").json()["updates"]["whatsapp_on"]
    assert _incoming(meta, "My code: AAAA-BBBB").status_code == 200
    assert "expired" in chat.pop()["text"]["body"]
    assert _incoming(meta, message, metadata={"phone_number_id": "9"}).status_code == 200
    assert _incoming(meta, message).status_code == 200
    reply = chat.pop()
    assert reply["to"] == f"+{PHONE}" and reply["text"]["body"].startswith("Connected")
    state = me.get(f"{AUTH}/me").json()["updates"]
    assert state["whatsapp_on"] and state["whatsapp_number"] == "•••• 3210"
    _incoming(meta, message)  # a code works once
    assert "expired" in chat.pop()["text"]["body"]

    # Only what needs an answer, or is about money.
    _notify(db, user, "@page posted", type_="launch_published")
    clock.advance(timedelta(minutes=1))
    assert deliver.run_once() == 0
    _notify(db, user, "New offer from Sunrise:\n₹2,500")
    clock.advance(timedelta(minutes=1))
    assert deliver.run_once() == 1
    sent = chat.pop()
    assert (sent["to"], sent["type"], sent["template"]["name"]) == (
        f"+{PHONE}",
        "template",
        "account_update",
    )
    body, button = sent["template"]["components"]
    assert [p["text"] for p in body["parameters"]] == [
        user.full_name.split()[0],
        "New offer from Sunrise: ₹2,500",
    ]
    assert unquote(button["parameters"][0]["text"]) == "app/offers/1"

    # STOP and START work from the phone; other messages get no answer.
    _incoming(meta, "Thanks!")
    assert chat == []
    _incoming(meta, " Stop. ")
    assert "no more" in chat.pop()["text"]["body"]
    assert not me.get(f"{AUTH}/me").json()["updates"]["whatsapp_on"]
    _incoming(meta, "START")
    assert me.get(f"{AUTH}/me").json()["updates"]["whatsapp_on"]
    chat.clear()
    _incoming(meta, "stop", sender="911234567890")
    assert chat == []  # not a number we know
    assert me.patch(f"{AUTH}/me/updates", json={"whatsapp_on": False}).status_code == 200
    state = me.delete(f"{AUTH}/me/whatsapp").json()["updates"]
    assert state["whatsapp_number"] is None
    assert db.scalar(select(UpdateChannel)) is None


def test_whatsapp_codes_expire(
    db: Session, make_user: MakeUser, client_for: ClientFor, chat: list[dict[str, Any]]
) -> None:
    user = make_user(Role.influencer)
    old = unquote(client_for(user).post(f"{AUTH}/me/whatsapp").json()["url"])
    clock.advance(timedelta(minutes=31))
    _incoming(client_for(None), old)
    assert "expired" in chat.pop()["text"]["body"]
    # People who hide their number are known by the id Meta gives us.
    new = unquote(client_for(user).post(f"{AUTH}/me/whatsapp").json()["url"])
    hidden = {"from_user_id": "IN.1349", "type": "text", "text": {"body": new}}
    _incoming(client_for(None), "", messages=[hidden])
    assert chat.pop()["recipient"] == "IN.1349"


def test_whatsapp_errors(
    db: Session, make_user: MakeUser, chat: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    user = make_user(Role.influencer)
    db.add(UpdateChannel(user_id=user.id, kind=ChannelKind.whatsapp, address=f"+{PHONE}"))
    db.commit()
    _notify(db, user, "New offer")
    clock.advance(timedelta(minutes=1))
    answer = {"code": 190, "message": "Token expired"}
    monkeypatch.setattr(httpx, "post", lambda *_, **__: httpx.Response(400, json={"error": answer}))
    assert deliver.run_once() == 0  # our token: everyone waits
    assert "Token expired" in deliver.problems[ChannelKind.whatsapp]
    channel = db.scalar(select(UpdateChannel).execution_options(populate_existing=True))
    assert channel is not None and channel.failures == 0
    answer = {"code": 131026, "message": "Not on WhatsApp"}
    assert deliver.run_once() == 0
    channel = db.scalar(select(UpdateChannel).execution_options(populate_existing=True))
    assert channel is not None and channel.failures == 1
