"""Connecting Instagram: proves who runs a page; its numbers then come from Instagram."""

import base64
import hashlib
import hmac
import json
from collections.abc import Callable
from datetime import timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.config import get_settings
from app.core.security import seal, unseal
from app.models import InfluencerProfile, InstagramAccount, LaunchBooking, Notification, User
from app.models.enums import Role
from app.services import instagram, instagram_accounts
from tests.conftest import ClientFor, MakeUser, login_as
from tests.factories import make_influencer
from tests.test_launch_bookings import _setup, _to_published

ME = "/api/v1/influencers/me"


class FakeInstagram:
    """Answers like Meta's documentation says, for one logged-in account."""

    def __init__(self) -> None:
        self.username, self.followers = "foodieraj", 24_300
        self.user_id, self.login_id = "17841400000000001", "9000000001"
        self.posts: dict[str, dict[str, int]] = {}
        self.expired = False
        self.broken: dict[str, Any] | Exception | None = None
        self.meanwhile: Callable[[], object] = lambda: None
        self.renewed = 0
        self.asked: list[str] = []

    def request(
        self, method: str, url: str, *, timeout: float, params: Any = None, data: Any = None
    ) -> httpx.Response:
        self.asked.append(url)
        if url == "https://api.instagram.com/oauth/access_token":
            assert method == "POST" and data["client_secret"] == "app-secret"
            assert data["grant_type"] == "authorization_code" and data["code"] == "the-code"
            short = {"access_token": "short", "user_id": self.login_id, "permissions": "…"}
            return httpx.Response(200, json={"data": [short]})
        host, _, path = url.removeprefix("https://").partition("/")
        assert (method, host) == ("GET", "graph.instagram.com")
        if self.expired:
            error = {"code": 190, "message": "Error validating access token"}
            return httpx.Response(400, json={"error": error})
        if path == "access_token":
            assert params["access_token"] == "short"
            return httpx.Response(200, json={"access_token": "long-1", "expires_in": 5_184_000})
        if path == "refresh_access_token":
            self.renewed += 1
            token = f"long-{self.renewed + 1}"
            return httpx.Response(200, json={"access_token": token, "expires_in": 5_184_000})
        assert params["access_token"] == f"long-{self.renewed + 1}"
        if path.endswith("/me"):
            self.meanwhile()
            if isinstance(self.broken, Exception):
                raise self.broken
            if self.broken:
                return httpx.Response(400, json={"error": self.broken})
            account = {
                "id": self.login_id,
                "user_id": self.user_id,
                "username": self.username,
                "followers_count": self.followers,
            }
            return httpx.Response(200, json=account)
        if path.endswith(f"/{self.user_id}/media"):
            media = [
                {"id": f"m-{code}", "permalink": f"https://www.instagram.com/reel/{code}/"}
                for code in self.posts
            ]
            return httpx.Response(200, json={"data": media, "paging": {"cursors": {}}})
        code = path.split("/m-")[1].removesuffix("/insights")
        numbers = [{"name": k, "values": [{"value": v}]} for k, v in self.posts[code].items()]
        return httpx.Response(200, json={"data": numbers})


@pytest.fixture
def ig(monkeypatch: pytest.MonkeyPatch) -> FakeInstagram:
    fake = FakeInstagram()
    monkeypatch.setattr(httpx, "request", fake.request)
    monkeypatch.setattr(instagram, "last_problem", None)
    monkeypatch.setattr(get_settings(), "instagram_app_id", "app-id")
    monkeypatch.setattr(get_settings(), "instagram_app_secret", "app-secret")
    return fake


def _state(client: Any) -> str:
    res = client.post(f"{ME}/instagram/start")
    assert res.status_code == 200, res.text
    return parse_qs(urlsplit(res.json()["url"]).query)["state"][0]


def _connect(client: Any) -> Any:
    return client.post(f"{ME}/instagram", json={"code": "the-code#_", "state": _state(client)})


def _row(db: Session) -> InstagramAccount | None:
    db.expire_all()
    return db.scalar(select(InstagramAccount).where(InstagramAccount.token.is_not(None)))


def _error(res: Any) -> tuple[int, str]:
    return res.status_code, res.json()["error"]["code"]


def _told(db: Session, user: User, kind: str) -> int:
    notes = select(Notification).where(Notification.user_id == user.id, Notification.type == kind)
    return len(db.scalars(notes).all())


def test_off_until_set_up(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    user = make_user(Role.influencer)
    make_influencer(db, user, "foodieraj")
    me = client_for(user)
    assert me.get(ME).json()["instagram"]["available"] is False
    assert _error(me.post(f"{ME}/instagram/start")) == (409, "instagram_off")
    form = {"signed_request": "x.y"}
    assert me.post("/api/v1/webhooks/instagram/removed", data=form).status_code == 404
    assert instagram_accounts.sync_due(db, clock.now()) == 0


def test_logging_in_proves_the_page_is_theirs(
    db: Session, make_user: MakeUser, client_for: ClientFor, ig: FakeInstagram
) -> None:
    user, stranger = make_user(Role.influencer), make_user(Role.influencer)
    make_influencer(db, user, "foodieraj")
    make_influencer(db, stranger, "someoneelse")
    me, other = client_for(user), client_for(stranger)

    url = urlsplit(me.post(f"{ME}/instagram/start").json()["url"])
    query = {k: v[0] for k, v in parse_qs(url.query).items()}
    assert (url.scheme, url.netloc, url.path) == ("https", "www.instagram.com", "/oauth/authorize")
    assert query["redirect_uri"].endswith("/app/instagram") and query["client_id"] == "app-id"
    assert "publish" not in query["scope"]  # reading only

    # Someone else's login can't be slipped into my session, and it has to be my page's account.
    body = {"code": "the-code", "state": _state(other)}
    assert _error(me.post(f"{ME}/instagram", json=body)) == (400, "wrong_login")
    assert _error(_connect(other)) == (409, "other_instagram")
    assert _row(db) is None

    out = _connect(me).json()
    assert out["instagram"]["username"] == "foodieraj" and out["follower_count"] == 24_300
    assert out["ownership_verified_at"] is not None and out["verification_status"] == "verified"
    row = _row(db)
    assert row is not None and "long-1" not in row.token and unseal(row.token) == "long-1"

    # The same account can't stand behind two pages.
    db.query(InfluencerProfile).filter_by(user_id=user.id).update({"handle": "old.name"})
    db.query(InfluencerProfile).filter_by(user_id=stranger.id).update({"handle": "foodieraj"})
    db.commit()
    assert _error(_connect(other)) == (409, "instagram_taken")
    # Until the first one lets go of it. Then it can also come back.
    assert me.delete(f"{ME}/instagram").json()["instagram"]["username"] is None
    assert _connect(other).status_code == 200
    assert other.delete(f"{ME}/instagram").status_code == 200
    assert _connect(other).json()["instagram"]["username"] == "foodieraj"


def test_a_connected_page_cannot_type_its_followers_or_swap_accounts(
    db: Session, make_user: MakeUser, client_for: ClientFor, ig: FakeInstagram
) -> None:
    user = make_user(Role.influencer)
    make_influencer(db, user, "foodieraj")
    me = client_for(user)
    _connect(me)
    link = "https://www.instagram.com/foodieraj/"
    out = me.patch(ME, json={"follower_count": 900_000, "bio": "Hi", "profile_url": link}).json()
    assert (out["follower_count"], out["verification_status"]) == (24_300, "verified")

    # Renamed on Instagram: they're told, and the new name needs no new check here.
    ig.username = "foodie.raj"
    clock.advance(timedelta(hours=25))
    assert instagram_accounts.sync_due(db, clock.now()) == 1
    assert _told(db, user, "instagram_renamed") == 1
    login_as(me, user)
    out = me.patch(ME, json={"bio": "Still me"}).json()
    assert out["instagram"]["username"] == "foodie.raj"
    out = me.patch(ME, json={"handle": "foodie.raj"}).json()
    assert (out["verification_status"], out["instagram"]["username"]) == ("verified", "foodie.raj")
    assert out["ownership_verified_at"] is not None

    # A link to another page is checked again. Another handle is another page: start over.
    out = me.patch(ME, json={"profile_url": "https://www.instagram.com/famous/"}).json()
    assert (out["verification_status"], out["instagram"]["username"]) == ("pending", "foodie.raj")
    out = me.patch(ME, json={"handle": "famous"}).json()
    assert out["instagram"]["username"] is None and out["ownership_verified_at"] is None


def test_the_daily_reading_renews_access_and_says_when_it_ended(
    db: Session, make_user: MakeUser, client_for: ClientFor, ig: FakeInstagram
) -> None:
    user = make_user(Role.influencer)
    make_influencer(db, user, "foodieraj")
    me = client_for(user)
    _connect(me)
    assert instagram_accounts.sync_due(db, clock.now()) == 0  # just read

    ig.followers = 31_000
    clock.advance(timedelta(days=35))
    assert instagram_accounts.sync_due(db, clock.now()) == 1
    row = _row(db)
    assert row is not None and unseal(row.token) == "long-2" and ig.renewed == 1
    login_as(me, user)
    # A jump that Instagram reports itself needs nobody's approval, now or at the next edit.
    assert me.patch(ME, json={"bio": "Hi"}).json()["verification_status"] == "verified"
    assert me.get(ME).json()["follower_count"] == 31_000

    ig.expired = True
    clock.advance(timedelta(days=2))
    for _ in range(2):
        instagram_accounts.sync_due(db, clock.now())
        db.commit()
    assert _told(db, user, "instagram_disconnected") == 1
    login_as(me, user)
    assert me.get(ME).json()["instagram"]["needs_login"] is True
    ig.expired, ig.renewed = False, 0
    assert _connect(me).json()["instagram"]["needs_login"] is False
    assert me.delete(f"{ME}/instagram").json()["instagram"]["username"] is None


def _published(db: Session, s: dict[str, Any], ig: FakeInstagram, code: str) -> LaunchBooking:
    booking = db.get(LaunchBooking, _to_published(db, s))
    assert booking is not None
    booking.post_url = f"https://www.instagram.com/reel/{code}/?igsh=abc"
    page = booking.influencer
    db.add(
        InstagramAccount(
            influencer_id=page.id,
            user_id=ig.user_id,
            login_id=ig.login_id,
            username=page.handle,
            token=seal("long-1"),
            token_expires_at=clock.now() + timedelta(days=60),
            synced_at=clock.now(),
            tried_at=clock.now(),
        )
    )
    ig.username = page.handle
    db.commit()
    return booking


def test_a_posts_results_come_from_instagram(
    db: Session, make_user: MakeUser, client_for: ClientFor, ig: FakeInstagram
) -> None:
    s = _setup(db, make_user, client_for)
    booking = _published(db, s, ig, "DAbc-1_x")
    ig.posts = {"DAbc-1_x": {"views": 52_000, "reach": 40_100, "shares": 900, "likes": 3100}}
    clock.advance(timedelta(hours=25))
    instagram_accounts.sync_due(db, clock.now())
    login_as(s["brand"], s["owner"])
    metrics = s["brand"].get(f"/api/v1/launch/bookings/{booking.id}").json()["metrics"]
    assert (metrics["views"], metrics["reach"], metrics["from_instagram"]) == (52_000, 40_100, True)
    assert metrics["confirmed_at"] is not None  # nobody has to send or confirm a screenshot

    ig.posts["DAbc-1_x"]["views"] = 60_000
    clock.advance(timedelta(hours=25))
    instagram_accounts.sync_due(db, clock.now())
    db.refresh(booking)
    assert booking.views == 60_000

    # Our team can still correct them, and then they stay that way.
    login_as(s["ops"], s["admin"])
    fix = s["ops"].post(
        f"/api/v1/launch/bookings/{booking.id}/metrics/confirm", json={"views": 59_000}
    )
    assert fix.status_code == 200 and fix.json()["metrics"]["from_instagram"] is False
    clock.advance(timedelta(hours=25))
    assert instagram_accounts.sync_due(db, clock.now()) == 1
    db.refresh(booking)
    assert booking.views == 59_000


def test_a_post_is_read_for_two_weeks(
    db: Session, make_user: MakeUser, client_for: ClientFor, ig: FakeInstagram
) -> None:
    booking = _published(db, _setup(db, make_user, client_for), ig, "DAbc-1_x")
    ig.posts = {"DAbc-1_x": {"views": 52_000}}
    clock.advance(timedelta(days=15))
    assert instagram_accounts.sync_due(db, clock.now()) == 1
    db.refresh(booking)
    assert (booking.views, booking.metrics_confirmed_at) == (None, None)


def test_numbers_our_team_confirmed_are_kept(
    db: Session, make_user: MakeUser, client_for: ClientFor, ig: FakeInstagram
) -> None:
    s = _setup(db, make_user, client_for)
    booking = _published(db, s, ig, "DAbc-1_x")
    booking.views, booking.metrics_submitted_at = 1000, clock.now()
    booking.metrics_confirmed_at = clock.now()
    db.commit()
    ig.posts = {"DAbc-1_x": {"views": 52_000}}
    clock.advance(timedelta(hours=25))
    assert instagram_accounts.sync_due(db, clock.now()) == 1
    db.refresh(booking)
    assert (booking.views, booking.metrics_from_instagram) == (1000, False)


def _signed(payload: dict[str, Any], secret: str = "app-secret") -> dict[str, str]:
    def pack(raw: bytes) -> str:
        return base64.urlsafe_b64encode(raw).decode().rstrip("=")

    body = pack(json.dumps(payload).encode())
    signature = pack(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest())
    return {"signed_request": f"{signature}.{body}"}


def test_people_can_remove_us_at_instagram_and_have_their_data_deleted(
    db: Session,
    make_user: MakeUser,
    client_for: ClientFor,
    ig: FakeInstagram,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    s = _setup(db, make_user, client_for)
    booking = _published(db, s, ig, "DAbc-1_x")
    ig.posts = {"DAbc-1_x": {"views": 52_000, "reach": 40_100}}
    clock.advance(timedelta(hours=25))
    instagram_accounts.sync_due(db, clock.now())
    meta = client_for(None)
    hooks = "/api/v1/webhooks/instagram"
    who = {"user_id": ig.login_id, "algorithm": "HMAC-SHA256"}
    for forged in (_signed(who, "guess"), {"signed_request": "nonsense"}, {"signed_request": "."}):
        assert meta.post(f"{hooks}/delete-data", data=forged).status_code == 403
    assert _row(db) is not None

    # First they remove us. The brand's report keeps the results, and we can't read any more.
    for _ in range(2):
        assert meta.post(f"{hooks}/removed", data=_signed(who)).json() == {"ok": True}
    assert _row(db) is None
    db.refresh(booking)
    assert booking.views == 52_000
    assert _told(db, s["users"][0], "instagram_disconnected") == 1

    # Then they ask Meta to have their data deleted, and it only sends us their id.
    out = meta.post(f"{hooks}/delete-data", data=_signed(who)).json()
    assert out["url"].endswith(f"/data-deletion?code={out['confirmation_code']}")
    db.refresh(booking)
    assert (booking.views, booking.reach, booking.metrics_confirmed_at) == (None, None, None)
    assert db.scalars(select(InstagramAccount)).all() == []
    assert _told(db, s["users"][0], "instagram_disconnected") == 2
    # Asked again, or for someone we don't know: fine, there's nothing left. An app has two secrets.
    monkeypatch.setattr(get_settings(), "meta_app_secret", "other-secret")
    for secret in ("app-secret", "other-secret"):
        res = meta.post(f"{hooks}/removed", data=_signed(who, secret))
        assert res.json() == {"ok": True}
    assert meta.post(f"{hooks}/removed", data=_signed(who, "")).status_code == 403


def test_leaving_while_we_read_wins(
    db: Session, make_user: MakeUser, client_for: ClientFor, ig: FakeInstagram
) -> None:
    s = _setup(db, make_user, client_for)
    booking = _published(db, s, ig, "DAbc-1_x")
    ig.posts = {"DAbc-1_x": {"views": 52_000}}
    clock.advance(timedelta(hours=25))
    meta, who = client_for(None), _signed({"user_id": ig.user_id})
    ig.meanwhile = lambda: meta.post("/api/v1/webhooks/instagram/delete-data", data=who)
    for ig.expired in (False, True):
        instagram_accounts.sync_due(db, clock.now())
        assert _row(db) is None
        assert (booking.views, booking.metrics_confirmed_at) == (None, None)


def test_one_bad_account_does_not_hold_up_the_rest(
    db: Session,
    make_user: MakeUser,
    client_for: ClientFor,
    ig: FakeInstagram,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = clock.now()
    for n, handle in enumerate(("first.page", "second.page")):
        page = make_influencer(db, make_user(Role.influencer), handle)
        old = now - timedelta(days=3 - n)
        account = {"user_id": f"1784{n}", "login_id": f"90{n}", "username": handle}
        times = {"token_expires_at": now + timedelta(days=50), "synced_at": old, "tried_at": old}
        db.add(InstagramAccount(influencer_id=page.id, token=seal("long-1"), **account, **times))
    db.commit()
    monkeypatch.setattr(instagram_accounts, "MAX_PER_RUN", 1)

    def read_since(when: Any) -> list[str]:
        db.expire_all()
        rows = select(InstagramAccount.influencer_id).where(InstagramAccount.synced_at >= when)
        pages = select(InfluencerProfile.handle).where(InfluencerProfile.id.in_(rows))
        return list(db.scalars(pages))

    ig.broken = httpx.ConnectError("no route")  # Instagram is down: nobody loses their turn
    assert instagram_accounts.sync_due(db, now) == 0
    ig.broken = {"code": 10, "message": "Not allowed for this account"}
    assert instagram_accounts.sync_due(db, now) == 0 and read_since(now) == []
    ig.broken, ig.username, ig.user_id = None, "second.page", "17841"
    assert instagram_accounts.sync_due(db, now) == 1 and read_since(now) == ["second.page"]
