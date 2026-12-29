import logging
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import ACCESS_COOKIE, REFRESH_COOKIE
from app.core import clock
from app.models import Notification, RefreshToken, User
from app.models.enums import Role
from app.services import auth as auth_service
from tests.conftest import DEFAULT_PASSWORD, ClientFor, MakeUser


def signup(client: TestClient, **overrides: object) -> dict:
    body = {
        "email": "Owner@Example.com",
        "password": "s3cret-pass",
        "full_name": "Ravi Kumar",
        "role": "business_owner",
    } | overrides
    return client.post("/api/v1/auth/signup", json=body).json()


def test_signup_logs_in_and_lowercases_email(client: TestClient) -> None:
    res = client.post(
        "/api/v1/auth/signup",
        json={
            "email": "  Owner@Example.COM ",
            "password": "s3cret-pass",
            "full_name": " Ravi Kumar ",
            "role": "business_owner",
            "phone": "+91 98765 43210",
        },
    )
    assert res.status_code == 201, res.text
    me = res.json()
    assert me["user"]["email"] == "owner@example.com"
    assert me["user"]["full_name"] == "Ravi Kumar"
    assert me["user"]["phone"] == "9876543210"
    assert me["user"]["role"] == "business_owner"
    assert me["business"] is None
    assert ACCESS_COOKIE in res.cookies and REFRESH_COOKIE in res.cookies
    assert client.get("/api/v1/auth/me").json()["user"]["email"] == "owner@example.com"


def test_signup_rejects_duplicate_email_case_insensitively(client: TestClient) -> None:
    signup(client)
    res = client.post(
        "/api/v1/auth/signup",
        json={
            "email": "OWNER@example.com",
            "password": "another-pass",
            "full_name": "X",
            "role": "influencer",
        },
    )
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "email_taken"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("role", "admin"),
        ("role", "business_staff"),
        ("password", "short"),
        ("email", "not-an-email"),
        ("phone", "12345"),
    ],
)
def test_signup_validation(client: TestClient, field: str, value: str) -> None:
    body = {
        "email": "a@example.com",
        "password": "s3cret-pass",
        "full_name": "A",
        "role": "influencer",
    } | {field: value}
    res = client.post("/api/v1/auth/signup", json=body)
    assert res.status_code == 422
    err = res.json()["error"]
    assert err["code"] == "validation_error"
    assert err["details"][0]["loc"][-1] == field


def test_login_success_and_failures(client: TestClient, make_user: MakeUser) -> None:
    make_user(Role.influencer, email="priya@example.com")
    bad = client.post(
        "/api/v1/auth/login", json={"email": "priya@example.com", "password": "wrong-password"}
    )
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "invalid_credentials"
    unknown = client.post(
        "/api/v1/auth/login", json={"email": "nobody@example.com", "password": DEFAULT_PASSWORD}
    )
    assert unknown.status_code == 401
    assert unknown.json()["error"]["message"] == bad.json()["error"]["message"]

    ok = client.post(
        "/api/v1/auth/login", json={"email": "PRIYA@example.com", "password": DEFAULT_PASSWORD}
    )
    assert ok.status_code == 200
    assert ok.json()["user"]["last_login_at"] is not None


def test_inactive_user_cannot_log_in_or_use_session(
    client: TestClient, make_user: MakeUser, client_for: ClientFor, db: Session
) -> None:
    user = make_user(Role.influencer, email="off@example.com", is_active=False)
    res = client.post(
        "/api/v1/auth/login", json={"email": "off@example.com", "password": DEFAULT_PASSWORD}
    )
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "account_disabled"
    assert client_for(user).get("/api/v1/auth/me").status_code == 401


def test_me_requires_auth(client: TestClient) -> None:
    res = client.get("/api/v1/auth/me")
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "unauthorized"


def test_access_token_expires_and_refresh_rotates(client: TestClient) -> None:
    signup(client)
    old_refresh = client.cookies.get(REFRESH_COOKIE)
    clock.advance(timedelta(minutes=16))
    assert client.get("/api/v1/auth/me").status_code == 401

    res = client.post("/api/v1/auth/refresh")
    assert res.status_code == 200
    new_refresh = client.cookies.get(REFRESH_COOKIE)
    assert new_refresh and new_refresh != old_refresh
    assert client.get("/api/v1/auth/me").status_code == 200


def test_refresh_token_reuse_revokes_family(client: TestClient, db: Session) -> None:
    signup(client)
    stolen = client.cookies.get(REFRESH_COOKIE)
    assert client.post("/api/v1/auth/refresh").status_code == 200
    current = client.cookies.get(REFRESH_COOKIE)

    clock.advance(timedelta(minutes=5))  # past the benign-race grace window
    client.cookies.set(REFRESH_COOKIE, stolen, path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 401

    client.cookies.set(REFRESH_COOKIE, current, path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 401
    assert all(t.revoked_at is not None for t in db.scalars(select(RefreshToken)))


def test_concurrent_refresh_within_grace_is_allowed(client: TestClient) -> None:
    signup(client)
    first = client.cookies.get(REFRESH_COOKIE)
    assert client.post("/api/v1/auth/refresh").status_code == 200
    client.cookies.set(REFRESH_COOKIE, first, path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 200


def test_refresh_token_expires(client: TestClient) -> None:
    signup(client)
    clock.advance(timedelta(days=31))
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_logout_revokes_refresh_and_clears_cookies(client: TestClient) -> None:
    signup(client)
    refresh = client.cookies.get(REFRESH_COOKIE)
    res = client.post("/api/v1/auth/logout")
    assert res.status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401
    client.cookies.set(REFRESH_COOKIE, refresh, path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_change_password(client: TestClient) -> None:
    signup(client, email="cp@example.com", password="first-pass")
    wrong = client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "nope-nope", "new_password": "second-pass"},
    )
    assert wrong.status_code == 400
    assert wrong.json()["error"]["code"] == "wrong_password"
    ok = client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "first-pass", "new_password": "second-pass"},
    )
    assert ok.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 200

    fresh = TestClient(client.app)
    assert (
        fresh.post(
            "/api/v1/auth/login", json={"email": "cp@example.com", "password": "first-pass"}
        ).status_code
        == 401
    )
    assert (
        fresh.post(
            "/api/v1/auth/login", json={"email": "cp@example.com", "password": "second-pass"}
        ).status_code
        == 200
    )


def _reset_token(db: Session, email: str) -> str:
    """What `double-manage reset-link` prints, without the address."""
    user = db.scalar(select(User).where(User.email == email))
    assert user is not None
    link = auth_service.create_reset_link(db, user)
    db.commit()
    return link.partition("/reset-password#token=")[2]


def test_forgot_and_reset_password(
    client: TestClient, make_user: MakeUser, db: Session, caplog: pytest.LogCaptureFixture
) -> None:
    """While email isn't set up, the team is asked to send the link."""
    admin = make_user(Role.admin)
    user = make_user(Role.influencer, email="forgetful@example.com")
    with caplog.at_level(logging.INFO):
        res = client.post("/api/v1/auth/forgot-password", json={"email": "forgetful@example.com"})
    assert res.status_code == 202
    note = db.scalar(select(Notification).where(Notification.user_id == admin.id))
    assert note is not None and note.type == "password_reset_requested"
    assert "forgetful@example.com" in note.body and note.link == f"/admin/users/{user.id}"
    assert "token" not in caplog.text + note.body  # an admin makes the link, once they're sure

    # Unknown emails get the same response, and nobody is told.
    same = client.post("/api/v1/auth/forgot-password", json={"email": "ghost@example.com"})
    assert same.status_code == 202 and same.json() == res.json()
    assert db.scalar(select(func.count()).select_from(Notification)) == 1

    token = _reset_token(db, "forgetful@example.com")
    done = client.post(
        "/api/v1/auth/reset-password", json={"token": token, "new_password": "brand-new-pass"}
    )
    assert done.status_code == 204
    again = client.post(
        "/api/v1/auth/reset-password", json={"token": token, "new_password": "other-pass-1"}
    )
    assert again.status_code == 400 and again.json()["error"]["code"] == "invalid_token"
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "forgetful@example.com", "password": "brand-new-pass"},
    )
    assert login.status_code == 200


def test_reset_token_expires(client: TestClient, make_user: MakeUser, db: Session) -> None:
    make_user(Role.influencer, email="late@example.com")
    token = _reset_token(db, "late@example.com")
    clock.advance(timedelta(minutes=61))
    res = client.post(
        "/api/v1/auth/reset-password", json={"token": token, "new_password": "brand-new-pass"}
    )
    assert res.status_code == 400


def test_update_account(client_for: ClientFor, make_user: MakeUser, db: Session) -> None:
    user = make_user(Role.influencer)
    c = client_for(user)
    res = c.patch("/api/v1/auth/me", json={"full_name": "New Name", "phone": "09876543210"})
    assert res.status_code == 200
    assert res.json()["user"]["full_name"] == "New Name"
    assert res.json()["user"]["phone"] == "9876543210"
    db.expire_all()
    assert db.get(User, user.id).phone == "9876543210"  # type: ignore[union-attr]


def test_login_rate_limited(client: TestClient, make_user: MakeUser) -> None:
    from app.core.rate_limit import limiter

    limiter.enabled = True
    body = {"email": "rl@example.com", "password": "wrong-password"}
    codes = [client.post("/api/v1/auth/login", json=body).status_code for _ in range(11)]
    assert codes[:10] == [401] * 10
    assert codes[10] == 429
    last = client.post("/api/v1/auth/login", json=body)
    assert last.json()["error"]["code"] == "rate_limited"
