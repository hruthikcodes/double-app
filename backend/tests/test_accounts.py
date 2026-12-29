"""People's accounts, for the team: finding, adding, changing, switching off, opening, deleting."""

from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import ACCESS_COOKIE, REFRESH_COOKIE
from app.core import clock, devices
from app.models import (
    AuditLog,
    Business,
    Deal,
    InfluencerProfile,
    Notification,
    UpdateChannel,
    User,
)
from app.models.enums import ChannelKind, Role
from app.services import mailer
from tests.conftest import DEFAULT_PASSWORD, ClientFor, MakeUser
from tests.factories import assign_staff, make_business, make_campaign, make_deal, make_influencer
from tests.scenario import offer_world

USERS = "/api/v1/admin/users"
ANDROID = (
    "Mozilla/5.0 (Linux; Android 14; SM-A146B) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Mobile Safari/537.36"
)


def _login(client: TestClient, email: str, password: str = DEFAULT_PASSWORD) -> dict[str, Any]:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()


def _error(res: Any) -> tuple[int, str]:
    return res.status_code, res.json()["error"]["code"]


def _recorded(db: Session, action: str) -> AuditLog:
    row = db.scalar(
        select(AuditLog).where(AuditLog.action == action).order_by(AuditLog.created_at.desc())
    )
    assert row is not None, action
    return row


@pytest.mark.parametrize("role", [r for r in Role if r != Role.admin])
def test_only_admins_reach_accounts(make_user: MakeUser, client_for: ClientFor, role: Role) -> None:
    me = make_user(role)
    client = client_for(me)
    assert client.get(USERS).status_code == 403
    assert client.get(f"{USERS}/{me.id}").status_code == 403
    assert client.post(USERS, json={}).status_code == 403
    assert client.patch(f"{USERS}/{me.id}", json={}).status_code == 403
    for action in ("status", "sign-out", "password-link", "message", "open", "delete"):
        assert client.post(f"{USERS}/{me.id}/{action}", json={}).status_code == 403, action
    assert client_for(None).get(USERS).status_code == 401


def test_finding_people(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    admin = client_for(make_user(Role.admin, email="asha@example.com", full_name="Asha Admin"))
    owner = make_user(Role.business_owner, email="mona@example.com", full_name="Mona")
    _, branch = make_business(db, owner, "Café Mocha")
    sam = assign_staff(db, make_user(Role.business_staff, full_name="Sam"), branch)
    sam.phone = "9876543210"
    db.commit()
    raj = make_user(Role.influencer, full_name="Raj")
    make_influencer(db, raj, "foodieraj")
    make_user(Role.influencer, full_name="Gone Girl", is_active=False)

    def found(**params: Any) -> list[tuple[str, str | None]]:
        res = admin.get(USERS, params={"sort": "name", **params})
        assert res.status_code == 200, res.text
        return [(u["full_name"], u["belongs_to"]) for u in res.json()["items"]]

    assert found(q="mocha") == [("Mona", "Café Mocha"), ("Sam", "Café Mocha")]
    assert found(q="@foodie") == [("Raj", "@foodieraj")]
    assert found(q="ASHA@") == [("Asha Admin", None)]
    for number in ("9876543210", "+91 98765 43210", "919876543210", "098765-43210", "98765 43"):
        assert found(q=number) == [("Sam", "Café Mocha")], number
    assert found(q="98 765 999") == []
    assert found(role="influencer") == [("Gone Girl", None), ("Raj", "@foodieraj")]
    assert found(is_active=False) == [("Gone Girl", None)]
    assert admin.get(USERS, params={"page_size": 2}).json()["total"] == 5

    detail = admin.get(f"{USERS}/{sam.id}").json()
    assert [(b["name"], b["business_name"]) for b in detail["branches"]] == [
        ("Café Mocha Chandanagar", "Café Mocha")
    ]
    assert detail["business"] is None and detail["is_you"] is False
    assert admin.get(f"{USERS}/{owner.id}").json()["business"]["name"] == "Café Mocha"
    assert admin.get(f"{USERS}/{raj.id}").json()["creator"]["handle"] == "foodieraj"
    assert admin.get(f"{USERS}/{branch.id}").status_code == 404
    assert "password" not in admin.get(f"{USERS}/{owner.id}").text


def test_devices_someone_is_logged_in_on(
    db: Session, app: Any, make_user: MakeUser, client_for: ClientFor
) -> None:
    raj = make_user(Role.influencer, email="raj@example.com")
    phone, laptop = TestClient(app, headers={"user-agent": ANDROID}), client_for(None)
    _login(phone, "raj@example.com")
    clock.advance(timedelta(minutes=20))
    assert phone.post("/api/v1/auth/refresh").status_code == 200  # still one device
    _login(laptop, "raj@example.com")
    admin = client_for(make_user(Role.admin))
    shown = admin.get(f"{USERS}/{raj.id}").json()["devices"]
    assert [d["name"] for d in shown] == ["Unknown device", "Chrome on Android"]
    assert shown[1]["since"] < shown[1]["last_used_at"]
    assert laptop.post("/api/v1/auth/logout").status_code == 204
    shown = admin.get(f"{USERS}/{raj.id}").json()["devices"]
    assert [d["name"] for d in shown] == ["Chrome on Android"]


@pytest.mark.parametrize(
    ("agent", "name"),
    [
        (ANDROID, "Chrome on Android"),
        ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) Version/18 Safari/604.1",
         "Safari on iPhone"),
        ("Mozilla/5.0 (Windows NT 10.0) Chrome/131.0 Safari/537.36 Edg/131.0", "Edge on Windows"),
        ("Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0",
         "Firefox on Linux"),
        ("curl/8.5.0", "Unknown device"),
        (None, "Unknown device"),
    ],
)  # fmt: skip
def test_device_names(agent: str | None, name: str) -> None:
    assert devices.describe(agent) == name


def test_adding_accounts(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    boss = make_user(Role.admin, full_name="Asha")
    other = make_user(Role.admin)
    admin = client_for(boss)
    _, branch = make_business(db, make_user(Role.business_owner))
    _, elsewhere = make_business(db, make_user(Role.business_owner), "Elsewhere")

    def add(**body: Any) -> Any:
        return admin.post(USERS, json={"full_name": "New Person", **body})

    res = add(role="influencer", email="New@Example.com", phone="98765 43210")
    assert res.status_code == 201, res.text
    made = res.json()
    assert (made["account"]["email"], made["account"]["phone"]) == ("new@example.com", "9876543210")
    me = _login(client_for(None), "new@example.com", made["temporary_password"])
    assert me["user"]["role"] == "influencer" and me["influencer"] is None
    assert _error(add(role="influencer", email="new@example.com")) == (409, "email_taken")

    # Staff need a branch, and only of one business.
    staff = {"role": "business_staff", "email": "till@example.com"}
    assert add(**staff).status_code == 422
    assert add(**staff, branch_ids=[str(branch.id), str(elsewhere.id)]).status_code == 422
    res = add(**staff, branch_ids=[str(branch.id)])
    assert res.status_code == 201
    till = _login(client_for(None), "till@example.com", res.json()["temporary_password"])
    assert [b["id"] for b in till["staff_branches"]] == [str(branch.id)]

    # Another admin only with the admin's own password, and the others hear about it.
    new_admin = {"role": "admin", "email": "second@example.com"}
    assert _error(add(**new_admin)) == (400, "wrong_password")
    assert _error(add(**new_admin, your_password="not-this-one")) == (400, "wrong_password")
    res = add(**new_admin, your_password=DEFAULT_PASSWORD)
    assert res.status_code == 201, res.text
    told = db.scalars(select(Notification).where(Notification.type == "admin_changed")).all()
    assert [n.user_id for n in told] == [other.id]
    assert "Done by Asha" in told[0].body
    assert _recorded(db, "user.created").actor_user_id == boss.id


def test_changing_details(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    admin = client_for(make_user(Role.admin))
    raj = make_user(Role.influencer, email="raj@example.com", full_name="Raj")
    raj.email_verified_at = clock.now()
    db.add(UpdateChannel(user_id=raj.id, kind=ChannelKind.email))
    db.commit()
    make_user(Role.influencer, email="taken@example.com")
    url = f"{USERS}/{raj.id}"

    res = admin.patch(url, json={"full_name": "Raj Kumar", "phone": "9876543210"})
    assert (res.json()["full_name"], res.json()["phone"]) == ("Raj Kumar", "9876543210")
    assert _recorded(db, "user.updated").data["full_name"] == {"old": "Raj", "new": "Raj Kumar"}
    assert admin.patch(url, json={"phone": None}).json()["phone"] is None
    count = select(func.count()).select_from(AuditLog).where(AuditLog.action == "user.updated")
    before = db.scalar(count)
    assert admin.patch(url, json={"full_name": "Raj Kumar"}).status_code == 200
    assert db.scalar(count) == before  # nothing changed, so nothing is recorded

    new = {"email": "Raj.New@example.com"}
    sure = {"your_password": DEFAULT_PASSWORD}
    assert _error(admin.patch(url, json=new)) == (400, "wrong_password")
    assert _error(admin.patch(url, json={"email": "taken@example.com"} | sure)) == (
        409,
        "email_taken",
    )
    res = admin.patch(url, json=new | sure)
    assert res.json()["email"] == "raj.new@example.com"
    # The new address has to be confirmed before anything is sent to it.
    assert (res.json()["email_confirmed"], res.json()["email_updates"]) == (False, False)
    _login(client_for(None), "raj.new@example.com")


def test_the_old_address_hears_about_a_new_one(
    db: Session, make_user: MakeUser, client_for: ClientFor, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[mailer.Email] = []
    monkeypatch.setattr(mailer, "enabled", lambda: True)
    monkeypatch.setattr(mailer, "send", sent.append)
    raj = make_user(Role.influencer, email="raj@example.com")
    res = client_for(make_user(Role.admin)).patch(
        f"{USERS}/{raj.id}",
        json={"email": "new@example.com", "your_password": DEFAULT_PASSWORD},
    )
    assert res.status_code == 200, res.text
    assert [m.to for m in sent] == ["raj@example.com"]
    assert "new@example.com" not in sent[0].intro + sent[0].footer


def test_disabling_and_enabling(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    admin = client_for(make_user(Role.admin))
    raj = make_user(Role.influencer, email="raj@example.com")
    phone = client_for(None)
    _login(phone, "raj@example.com")
    clock.advance(timedelta(seconds=2))
    url = f"{USERS}/{raj.id}/status"
    res = admin.post(url, json={"is_active": False, "reason": "Fake bills"})
    assert res.json()["is_active"] is False and res.json()["devices"] == []
    assert phone.get("/api/v1/auth/me").status_code == 401
    assert phone.post("/api/v1/auth/refresh").status_code == 401
    assert _recorded(db, "user.disabled").data == {"reason": "Fake bills"}

    assert admin.post(url, json={"is_active": True}).json()["is_active"] is True
    # The old session doesn't come back to life; logging in works again.
    assert phone.get("/api/v1/auth/me").status_code == 401
    clock.advance(timedelta(seconds=2))
    _login(phone, "raj@example.com")


def test_there_is_always_an_admin(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    asha, bela = make_user(Role.admin), make_user(Role.admin)
    off = {"is_active": False}
    client = client_for(asha)
    assert _error(client.post(f"{USERS}/{asha.id}/status", json=off)) == (409, "your_own_account")
    assert _error(client.post(f"{USERS}/{asha.id}/sign-out")) == (409, "your_own_account")
    assert client.post(f"{USERS}/{bela.id}/status", json=off).status_code == 200
    # Whoever was switched off can't switch the other off in return.
    assert client_for(bela).post(f"{USERS}/{asha.id}/status", json=off).status_code == 401


def test_signing_someone_out_everywhere(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    admin = client_for(make_user(Role.admin))
    raj = make_user(Role.influencer, email="raj@example.com")
    raj.failed_logins, raj.login_paused_until = 12, clock.now() + timedelta(minutes=5)
    db.commit()
    phone = client_for(raj)
    assert phone.get("/api/v1/auth/me").status_code == 200
    assert admin.get(f"{USERS}/{raj.id}").json()["login_paused_until"] is not None
    res = admin.post(f"{USERS}/{raj.id}/sign-out")
    assert res.status_code == 200, res.text
    assert (res.json()["devices"], res.json()["login_paused_until"]) == ([], None)
    assert phone.get("/api/v1/auth/me").status_code == 401  # even within the same second
    _login(client_for(None), "raj@example.com")


def test_password_link(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    admin = client_for(make_user(Role.admin))
    raj = make_user(Role.influencer, email="raj@example.com")
    url = f"{USERS}/{raj.id}/password-link"
    assert _error(admin.post(url, json={})) == (400, "wrong_password")
    res = admin.post(url, json={"your_password": DEFAULT_PASSWORD})
    assert res.status_code == 200 and res.headers["cache-control"] == "no-store"
    token = res.json()["url"].partition("#token=")[2]
    row = _recorded(db, "user.reset_link_created")
    assert token and token not in str(row.data)
    done = client_for(None).post(
        "/api/v1/auth/reset-password", json={"token": token, "new_password": "mango tractor 7"}
    )
    assert done.status_code == 204
    _login(client_for(None), "raj@example.com", "mango tractor 7")
    assert _recorded(db, "user.password_reset").actor_user_id == raj.id

    raj.is_active = False
    db.commit()
    res = admin.post(url, json={"your_password": DEFAULT_PASSWORD})
    assert _error(res) == (409, "account_disabled")


def test_guessing_the_admins_password_is_limited(
    make_user: MakeUser, client_for: ClientFor
) -> None:
    from app.core.rate_limit import limiter

    limiter.enabled = True
    admin, raj = client_for(make_user(Role.admin)), make_user(Role.influencer)
    url = f"{USERS}/{raj.id}/password-link"
    codes = [admin.post(url, json={"your_password": f"guess-{n}"}).status_code for n in range(6)]
    assert codes == [400] * 5 + [429]


def test_sending_a_message(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    raj = make_user(Role.influencer)
    res = client_for(make_user(Role.admin)).post(
        f"{USERS}/{raj.id}/message", json={"title": "Your invoice", "body": "It's on its way."}
    )
    assert res.status_code == 204, res.text
    [note] = client_for(raj).get("/api/v1/notifications").json()["items"]
    assert (note["title"], note["body"]) == ("Your invoice", "It's on its way.")
    assert _recorded(db, "user.message_sent").entity_id == str(raj.id)


# ---- opening ---------------------------------------------------------------------------------


def test_a_message_to_everyone(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    asha, mona = make_user(Role.admin), make_user(Role.business_owner)
    raj, zoya = make_user(Role.influencer), make_user(Role.influencer)
    make_user(Role.influencer, is_active=False)
    admin = client_for(asha)
    news = {"title": "Closed on Diwali", "body": "Payments go out a day later."}
    url = f"{USERS}/messages"
    assert _error(admin.post(url, json=news)) == (400, "wrong_password")
    news["your_password"] = DEFAULT_PASSWORD
    assert admin.post(url, json={**news, "role": "admin"}).status_code == 422
    assert admin.post(url, json=news).json() == {"people": 3}
    assert admin.post(url, json={**news, "role": "influencer"}).json() == {"people": 2}
    assert _recorded(db, "message.sent").data["to"] == "all creators"

    def told(user: User) -> list[str]:
        items = admin.get(f"{USERS}/{user.id}/notifications").json()["items"]
        return [n["title"] for n in items]

    assert told(mona) == ["Closed on Diwali"]
    assert told(raj) == told(zoya) == ["Closed on Diwali"] * 2
    assert told(asha) == []
    client_for(raj).post("/api/v1/notifications/read", json={})
    [latest, _] = admin.get(f"{USERS}/{raj.id}/notifications").json()["items"]
    assert latest["read_at"] is not None
    assert client_for(raj).get(f"{USERS}/{mona.id}/notifications").status_code == 403
    assert client_for(raj).post(url, json=news).status_code == 403


@pytest.fixture
def asha(make_user: MakeUser) -> User:
    return make_user(Role.admin, email="asha@example.com", full_name="Asha")


@pytest.fixture
def admin(asha: User, client: TestClient) -> TestClient:
    """Really logged in, so opening an account replaces the cookie as it does in a browser."""
    _login(client, asha.email)
    return client


def _open(admin: TestClient, user: User) -> dict[str, Any]:
    res = admin.post(f"{USERS}/{user.id}/open")
    assert res.status_code == 200, res.text
    return res.json()


def test_an_opened_account_does_what_its_owner_can(
    db: Session, make_user: MakeUser, client_for: ClientFor, asha: User, admin: TestClient
) -> None:
    w = offer_world(db, make_user)
    campaign = make_campaign(db, w.business, [w.branch], w.owner, title="Dinner")
    client = client_for(w.owner)
    res = client.post(
        f"/api/v1/campaigns/{campaign.id}/deals", json={"influencer_id": str(w.influencer.id)}
    )
    assert res.status_code == 201, res.text
    deal_id = res.json()["id"]

    accept = f"/api/v1/deals/{deal_id}/accept"
    assert admin.post(accept, json={}).status_code == 409  # as an admin, on the business's side

    me = _open(admin, w.influencer_user)
    assert (me["user"]["full_name"], me["influencer"]["handle"]) == ("Raj", "foodieraj")
    assert me["opened_by"]["name"] == "Asha"
    assert admin.get("/api/v1/auth/me").json()["opened_by"]["name"] == "Asha"
    # Exactly their rights: nothing of an admin's, nothing of anyone else's.
    assert admin.get(USERS).status_code == 403
    assert admin.get(f"/api/v1/businesses/{w.business.id}").status_code == 403
    res = admin.post(accept, json={"message": "Yes, by phone"})
    assert res.status_code == 200, res.text
    assert res.json()["events"][-1]["actor_name"] == "NextBanyan for Raj"
    assert res.json()["events"][-1]["actor_side"] == "influencer"

    row = _recorded(db, "deal.accepted")
    assert row.actor_user_id == asha.id
    assert row.data["on_behalf_of"] == str(w.influencer_user.id)
    assert _recorded(db, "user.account_opened").actor_user_id == asha.id
    note = db.scalar(
        select(Notification).where(
            Notification.user_id == w.influencer_user.id, Notification.type == "account_opened"
        )
    )
    assert note is not None

    # Back to the admin's own account.
    back = admin.post("/api/v1/auth/refresh").json()
    assert (back["user"]["full_name"], back["opened_by"]) == ("Asha", None)
    assert admin.get(USERS).status_code == 200
    # A second visit the same day isn't announced again.
    _open(admin, w.influencer_user)
    count = select(func.count()).select_from(Notification)
    assert db.scalar(count.where(Notification.type == "account_opened")) == 1


def test_some_things_stay_personal(
    db: Session, make_user: MakeUser, client_for: ClientFor, admin: TestClient
) -> None:
    raj = make_user(Role.influencer, full_name="Raj")
    make_influencer(db, raj, "foodieraj")
    db.add(Notification(user_id=raj.id, type="x", title="For Raj", body=""))
    db.commit()
    _open(admin, raj)
    auth = "/api/v1/auth"
    password = {"current_password": DEFAULT_PASSWORD, "new_password": "mango tractor 7"}
    for res in (
        admin.post(f"{auth}/change-password", json=password),
        admin.patch(f"{auth}/me/updates", json={"email_on": True}),
        admin.post(f"{auth}/me/whatsapp"),
        admin.post("/api/v1/influencers/me/instagram/start"),
        admin.post("/api/v1/influencers/me/instagram", json={"code": "x", "state": "y"}),
    ):
        assert _error(res) == (403, "not_your_account"), res.request.url
    # Reading their news doesn't mark it as read for them.
    unread = admin.post("/api/v1/notifications/read", json={}).json()["count"]
    assert unread == client_for(raj).get("/api/v1/notifications/unread-count").json()["count"] == 2


def test_an_opened_account_closes_by_itself(
    db: Session, make_user: MakeUser, client_for: ClientFor, asha: User
) -> None:
    raj = make_user(Role.influencer)

    def visit() -> TestClient:
        client = client_for(None)
        _login(client, "asha@example.com")
        _open(client, raj)
        assert client.get("/api/v1/auth/me").json()["user"]["id"] == str(raj.id)
        return client

    client = visit()
    clock.advance(timedelta(minutes=61))
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.post("/api/v1/auth/refresh").json()["user"]["id"] == str(asha.id)

    # It ends with the admin's own access: signed out, disabled, or no admin any more.
    client = visit()
    clock.advance(timedelta(seconds=2))
    asha.sessions_valid_from = clock.now()
    db.commit()
    assert client.get("/api/v1/auth/me").status_code == 401
    clock.advance(timedelta(seconds=2))
    client = visit()
    asha.is_active = False
    db.commit()
    assert client.get("/api/v1/auth/me").status_code == 401
    asha.is_active, asha.role = True, Role.influencer
    db.commit()
    assert client.get("/api/v1/auth/me").status_code == 401


def test_what_cannot_be_opened(make_user: MakeUser, asha: User, admin: TestClient) -> None:
    other = make_user(Role.admin)
    gone = make_user(Role.influencer, is_active=False)
    assert _error(admin.post(f"{USERS}/{other.id}/open")) == (403, "forbidden")
    assert _error(admin.post(f"{USERS}/{asha.id}/open")) == (403, "forbidden")
    assert _error(admin.post(f"{USERS}/{gone.id}/open")) == (409, "account_disabled")
    # An open account is no way to open the next one.
    first, second = make_user(Role.influencer), make_user(Role.influencer)
    _open(admin, first)
    assert admin.post(f"{USERS}/{second.id}/open").status_code == 403


def test_opening_leaves_the_admins_login_alone(make_user: MakeUser, admin: TestClient) -> None:
    refresh = admin.cookies[REFRESH_COOKIE]
    access = admin.cookies[ACCESS_COOKIE]
    _open(admin, make_user(Role.influencer))
    assert admin.cookies[REFRESH_COOKIE] == refresh and admin.cookies[ACCESS_COOKIE] != access


# ---- deleting --------------------------------------------------------------------------------


def _delete(admin: TestClient, user: User, password: str | None = DEFAULT_PASSWORD) -> Any:
    return admin.post(f"{USERS}/{user.id}/delete", json={"your_password": password})


def test_deleting_an_account_that_did_nothing(
    db: Session, make_user: MakeUser, client_for: ClientFor, admin: TestClient
) -> None:
    owner = make_user(Role.business_owner, full_name="Oops")
    _, branch = make_business(db, owner)
    assign_staff(db, make_user(Role.business_staff), branch)
    raj = make_user(Role.influencer)
    deleted = {str(owner.id), str(raj.id)}
    make_influencer(db, raj, "foodieraj")
    client_for(raj).patch("/api/v1/influencers/me", json={"bio": "Hello"})
    assert _error(_delete(admin, owner, None)) == (400, "wrong_password")
    assert _delete(admin, owner).status_code == 204
    assert _delete(admin, raj).status_code == 204
    db.expunge_all()
    assert db.scalars(select(User.role)).all() == [Role.admin]
    assert not db.scalar(select(func.count()).select_from(Business))
    assert not db.scalar(select(func.count()).select_from(InfluencerProfile))
    # Only that it happened is kept, not what was recorded about them.
    kept = {(r.entity_id, r.action) for r in db.scalars(select(AuditLog))}
    assert {row for row in kept if row[1] != "user.logged_in"} == {
        (user_id, "user.deleted") for user_id in deleted
    }


def test_accounts_with_history_stay(
    db: Session, make_user: MakeUser, asha: User, admin: TestClient
) -> None:
    w = offer_world(db, make_user)
    for user in (w.owner, w.influencer_user):
        assert _error(_delete(admin, user)) == (409, "has_history")
    assert _error(_delete(admin, make_user(Role.admin))) == (409, "admin_account")
    assert _error(_delete(admin, asha)) == (409, "admin_account")
    # A creator with a deal that was never answered counts too.
    priya = make_user(Role.influencer)
    make_deal(db, w.campaign, make_influencer(db, priya, "priya"), slug="priya")
    assert _error(_delete(admin, priya)) == (409, "has_history")
    assert db.scalar(select(func.count()).select_from(Deal)) == 2
