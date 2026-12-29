"""Protections for accounts and for what "verified" means: guessing passwords, stolen sessions,
inflated numbers, moved goalposts and floods."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import ACCESS_COOKIE, REFRESH_COOKIE
from app.core import clock, passwords, security
from app.core.errors import AppError
from app.jobs.verify import run_verification
from app.models import (
    City,
    InfluencerProfile,
    LaunchClick,
    PasswordResetToken,
    RefreshToken,
    User,
)
from app.models.enums import Role, VerificationStatus
from app.services import auth as auth_service
from app.services import launch_tracking
from tests.conftest import DEFAULT_PASSWORD, ClientFor, MakeUser
from tests.factories import make_influencer, seen
from tests.scenario import offer_world
from tests.test_launch_bookings import _booking, _setup


def _login(client: TestClient, email: str, password: str) -> tuple[int, str | None]:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    return res.status_code, None if res.status_code == 200 else res.json()["error"]["code"]


@pytest.mark.parametrize(
    "password",
    [
        "password",
        "P@ssw0rd2026",
        "Welcome@123",
        "qwertyuiop",
        "aaaaaaaa",
        "9876543210",
        "15081998",
        "nextbanyan1",
        "JaiShreeRam1",
        "Ravi@1234",
        "ravikumar99",
        "mochacafe#1",
    ],
)
def test_easy_passwords_are_refused(password: str) -> None:
    with pytest.raises(AppError) as exc:
        passwords.check(password, email="mocha.cafe@example.com", full_name="Ravi Kumar")
    assert exc.value.code == "weak_password"


@pytest.mark.parametrize(
    "password", ["mango window tractor", "s3cret-pass", "Kx9#mQ2v", "ravi-7Lkw"]
)
def test_other_passwords_are_fine(password: str) -> None:
    passwords.check(password, email="mocha.cafe@example.com", full_name="Ravi Kumar")


def test_signup_and_password_changes_refuse_easy_passwords(
    client: TestClient, make_user: MakeUser, client_for: ClientFor
) -> None:
    body = {"email": "a@example.com", "full_name": "Asha", "role": "influencer"}
    res = client.post("/api/v1/auth/signup", json=body | {"password": "password123"})
    assert (res.status_code, res.json()["error"]["code"]) == (422, "weak_password")
    res = client_for(make_user()).post(
        "/api/v1/auth/change-password",
        json={"current_password": DEFAULT_PASSWORD, "new_password": "welcome1"},
    )
    assert (res.status_code, res.json()["error"]["code"]) == (422, "weak_password")


def test_guessing_pauses_new_devices_but_not_the_owners(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    make_user(email="mona@example.com")
    phone, attacker, laptop = client_for(None), client_for(None), client_for(None)
    assert _login(phone, "mona@example.com", DEFAULT_PASSWORD) == (200, None)
    for _ in range(auth_service.FREE_ATTEMPTS):
        assert _login(attacker, "mona@example.com", "guess-guess") == (401, "invalid_credentials")
    # Now even the right password is refused on a new device, so guessing on tells nothing…
    assert _login(attacker, "mona@example.com", DEFAULT_PASSWORD) == (429, "too_many_attempts")
    # …while the owner's own phone still gets in, and that ends the pause.
    phone.cookies.delete(ACCESS_COOKIE)
    assert _login(phone, "mona@example.com", "mistyped-it") == (401, "invalid_credentials")
    assert _login(phone, "mona@example.com", DEFAULT_PASSWORD) == (200, None)
    assert _login(laptop, "mona@example.com", DEFAULT_PASSWORD) == (200, None)

    # Someone else's device cookie doesn't help an attacker, and pauses grow and end by themselves.
    make_user(email="other@example.com")
    assert _login(attacker, "other@example.com", DEFAULT_PASSWORD) == (200, None)
    for _ in range(auth_service.FREE_ATTEMPTS):
        _login(attacker, "mona@example.com", "guess-guess")
    assert _login(attacker, "mona@example.com", "guess-guess") == (429, "too_many_attempts")
    clock.advance(timedelta(minutes=1, seconds=1))
    assert _login(attacker, "mona@example.com", "guess-guess") == (401, "invalid_credentials")
    clock.advance(timedelta(minutes=1, seconds=1))
    assert _login(attacker, "mona@example.com", "guess-guess") == (429, "too_many_attempts")
    clock.advance(timedelta(minutes=1))
    assert _login(client_for(None), "mona@example.com", DEFAULT_PASSWORD) == (200, None)


def test_changing_the_password_ends_every_other_session_at_once(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    user = make_user(email="mona@example.com")
    mine, thief = client_for(None), client_for(None)
    for c in (mine, thief):
        assert _login(c, "mona@example.com", DEFAULT_PASSWORD) == (200, None)
    old_refresh = thief.cookies[REFRESH_COOKIE]
    assert thief.post("/api/v1/auth/refresh").status_code == 200
    links = [auth_service.create_reset_link(db, user) for _ in range(2)]
    db.commit()
    clock.advance(timedelta(seconds=2))

    res = mine.post(
        "/api/v1/auth/change-password",
        json={"current_password": DEFAULT_PASSWORD, "new_password": "mango window tractor"},
    )
    assert res.status_code == 200, res.text
    assert mine.get("/api/v1/auth/me").status_code == 200  # this device stays logged in
    assert thief.get("/api/v1/auth/me").status_code == 401  # not after 15 minutes: now
    assert thief.post("/api/v1/auth/refresh").status_code == 401
    # The token replaced seconds ago is only good while its session is.
    thief.cookies.clear()
    thief.cookies.set(REFRESH_COOKIE, old_refresh)
    assert thief.post("/api/v1/auth/refresh").status_code == 401
    # Reset links asked for before the change are dead too.
    for link in links:
        res = client_for(None).post(
            "/api/v1/auth/reset-password",
            json={"token": link.rsplit("=", 1)[-1], "new_password": "another good one"},
        )
        assert (res.status_code, res.json()["error"]["code"]) == (400, "invalid_token")


def test_a_flood_of_logins_waits_instead_of_using_all_memory(
    client: TestClient, make_user: MakeUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_user(email="mona@example.com")
    monkeypatch.setattr(security, "HASHING_WAIT_SECONDS", 0.01)
    for _ in range(security.MAX_HASHING):
        assert security._hashing.acquire(blocking=False)
    try:
        assert _login(client, "mona@example.com", DEFAULT_PASSWORD) == (503, "busy")
    finally:
        for _ in range(security.MAX_HASHING):
            security._hashing.release()
    assert _login(client, "mona@example.com", DEFAULT_PASSWORD) == (200, None)


def test_expired_sessions_are_deleted_after_a_week(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    user = make_user(email="mona@example.com")
    _login(client_for(None), "mona@example.com", DEFAULT_PASSWORD)
    auth_service.create_reset_link(db, user)
    db.commit()

    def left() -> tuple[int, int]:
        counts = [
            db.scalar(select(func.count()).select_from(t))
            for t in (RefreshToken, PasswordResetToken)
        ]
        return counts[0] or 0, counts[1] or 0

    run_verification(db)
    assert left() == (1, 1)
    clock.advance(timedelta(days=8))
    run_verification(db)
    assert left() == (1, 0)
    clock.advance(timedelta(days=60))
    run_verification(db)
    assert left() == (0, 0)


def _status(db: Session, user: User) -> VerificationStatus:
    db.expire_all()
    profile = db.scalar(select(InfluencerProfile).where(InfluencerProfile.user_id == user.id))
    assert profile is not None
    return profile.verification_status


def test_a_verified_badge_belongs_to_the_account_and_numbers_the_team_saw(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    user, admin = make_user(Role.influencer), client_for(make_user(Role.admin))
    profile = make_influencer(db, user, "foodieraj", follower_count=20_000)
    profile.ownership_verified_at = clock.now()
    db.commit()
    me = client_for(user)

    def save(**changes: object) -> dict:
        res = me.patch("/api/v1/influencers/me", json=changes)
        assert res.status_code == 200, res.text
        return res.json()

    def approve() -> None:
        body = {"status": "verified", "review_key": seen(admin, profile.id)}
        res = admin.post(f"/api/v1/admin/influencers/{profile.id}/verification", json=body)
        assert res.status_code == 200, res.text

    # Ordinary edits and normal growth keep the badge, but small steps can't add up to a big one.
    save(bio="Street food, daily", follower_count=24_000)
    assert _status(db, user) == VerificationStatus.verified
    out = save(follower_count=28_000)
    assert out["verification_status"] == "pending" and "follower count" in out["verification_note"]
    approve()
    save(follower_count=33_000)
    assert _status(db, user) == VerificationStatus.verified  # compared with the approved 28,000
    save(follower_count=20_000)
    assert _status(db, user) == VerificationStatus.verified  # fewer is never a problem

    # Launch prices follow reach, so a number that wasn't there before is checked as well.
    assert save(median_reach=90_000)["verification_status"] == "pending"
    approve()

    # Another handle, platform or link is another account: badge and ownership are checked again.
    out = save(platform="youtube")
    assert out["verification_status"] == "pending" and out["ownership_verified_at"] is None


def test_the_refund_window_cannot_grow_after_a_sale(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    w = offer_world(db, make_user)
    owner = client_for(w.owner)
    url = f"/api/v1/campaigns/{w.campaign.id}"
    assert owner.patch(url, json={"refund_window_days": 5}).status_code == 200
    code = client_for(None).post(f"/api/v1/offers/{w.slug}/codes", json={"phone": "9876543210"})
    assert code.status_code in (200, 201), code.text
    res = client_for(w.staff).post(
        "/api/v1/redeem",
        json={
            "code": code.json()["code"],
            "branch_id": str(w.branch.id),
            "bill_amount_paise": 60_000,
            "bill_number": "INV-1",
        },
    )
    assert res.status_code == 201, res.text
    res = owner.patch(url, json={"refund_window_days": 30})
    assert (res.status_code, res.json()["error"]["code"]) == (409, "refund_window_fixed")
    assert owner.patch(url, json={"refund_window_days": 2}).status_code == 200


def test_a_click_flood_does_not_fill_the_database(
    db: Session, make_user: MakeUser, client_for: ClientFor, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(launch_tracking, "KEPT_INVALID_PER_HOUR", 5)
    s = _setup(db, make_user, client_for, pages=1, pages_needed=1)
    booking = _booking(db, s["cid"], s["profiles"][0])

    def click(ip: str) -> LaunchClick | None:
        stored = launch_tracking.record_click(
            db, booking, ip=ip, user_agent="curl/8", visitor_id=None
        )
        db.flush()
        return stored

    assert [click("203.0.113.9") is not None for _ in range(7)] == [True] * 5 + [False] * 2
    assert click("203.0.113.10") is not None  # other addresses aren't affected
    clock.advance(timedelta(hours=1, minutes=1))
    assert click("203.0.113.9") is not None


def test_a_wrong_phone_number_is_explained(make_user: MakeUser, client_for: ClientFor) -> None:
    res = client_for(make_user(Role.admin)).post(
        "/api/v1/admin/businesses",
        json={
            "owner_email": "new@example.com",
            "owner_name": "New Owner",
            "owner_phone": "12",
            "business": {"name": "New", "category": "cafe"},
            "branch": {"name": "Main", "address": "Main Road", "locality_id": "x"},
        },
    )
    assert res.status_code == 422
    assert ["body", "owner_phone"] in [d["loc"] for d in res.json()["error"]["details"]]


def test_a_page_cannot_swap_what_an_admin_is_looking_at(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    """It shows its own handle and numbers, then changes them just before "Approve" is pressed."""
    user, admin = make_user(Role.influencer), client_for(make_user(Role.admin))
    page = make_influencer(db, user, "smallpage", follower_count=2_000)
    page.verification_status = VerificationStatus.pending
    db.commit()
    me, url = client_for(user), f"/api/v1/admin/influencers/{page.id}"

    def decide(what: str, key: str | None) -> tuple[int, str | None]:
        yes = {"status": "verified"} if what == "verification" else {"verified": True}
        res = admin.post(f"{url}/{what}", json=yes | {"review_key": key})
        return res.status_code, res.json().get("error", {}).get("code")

    key = seen(admin, page.id)
    assert me.patch("/api/v1/influencers/me", json={"bio": "Hello"}).status_code == 200
    assert seen(admin, page.id) == key  # nothing the team checks

    city = str(db.scalars(select(City.id)).first())
    for change in (
        lambda: me.patch("/api/v1/influencers/me", json={"handle": "famouspage"}),
        lambda: me.patch("/api/v1/influencers/me", json={"follower_count": 900_000}),
        lambda: me.put(
            "/api/v1/influencers/me/audience",
            json={"cities": [{"city_id": city, "share_bps": 9_900}], "localities": [], "ages": []},
        ),
    ):
        key = seen(admin, page.id)
        res = change()
        assert res.status_code == 200, res.text
        for what in ("ownership", "verification"):
            assert decide(what, key) == (409, "profile_changed")
            assert decide(what, None) == (409, "profile_changed")
    db.refresh(page)
    assert page.ownership_verified_at is None
    assert page.verification_status == VerificationStatus.pending
    assert decide("ownership", seen(admin, page.id)) == (200, None)
