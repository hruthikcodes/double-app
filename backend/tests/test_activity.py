"""What everyone did, in sentences, for the team."""

import csv
import io
from datetime import date, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core import clock
from app.models import User
from app.models.enums import RedemptionStatus, Role
from app.services import activity, audit
from tests.conftest import ClientFor, MakeUser
from tests.factories import make_redemption
from tests.scenario import offer_world

ACTIVITY = "/api/v1/admin/activity"


def _said(client: TestClient, **params: Any) -> list[str]:
    res = client.get(ACTIVITY, params={"page_size": 100, **params})
    assert res.status_code == 200, res.text
    return [f"{e['who']} {e['text']}" for e in res.json()["items"]]


def test_only_admins_see_what_everyone_did(client_for: ClientFor, make_user: MakeUser) -> None:
    for role in (Role.business_owner, Role.business_staff, Role.influencer):
        client = client_for(make_user(role))
        assert client.get(ACTIVITY).status_code == 403
        assert client.get(f"{ACTIVITY}/download.csv").status_code == 403


def test_sentences(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    w = offer_world(db, make_user, title="Dinner")
    asha = make_user(Role.admin, full_name="Asha")
    admin, owner, raj = client_for(asha), client_for(w.owner), client_for(w.influencer_user)

    admin.patch("/api/v1/admin/settings", json={"values": {"fee_cap_paise": 100000}})
    raj.patch("/api/v1/auth/me", json={"phone": "9876543210"})
    admin.patch(f"/api/v1/admin/users/{w.influencer_user.id}", json={"full_name": "Raj K"})
    owner.patch(f"/api/v1/branches/{w.branch.id}", json={"name": "Miyapur"})
    owner.post(f"/api/v1/campaigns/{w.campaign.id}/status", json={"action": "pause"})
    owner.post(f"/api/v1/deals/{w.deal.id}/end", json={})
    client_for(None).post(
        "/api/v1/leads", json={"name": "Priya", "email": "p@example.com", "business_name": "Bakes"}
    )
    client_for(None).post("/api/v1/auth/forgot-password", json={"email": w.owner.email})
    clock.advance(timedelta(seconds=1))
    assert _said(admin) == [
        "Someone asked for a new password for Mona Owner",
        "Priya sent an enquiry for Bakes",
        "Mona Owner ended the deal of @foodieraj in Dinner",
        "Mona Owner paused the campaign Dinner",
        "Mona Owner changed the branch Miyapur (Café Mocha)",
        "Asha changed Raj K's name or phone",
        "Raj K changed their name or phone",
        "Asha changed the setting “NextBanyan fee cap per campaign”",
    ]
    items = admin.get(ACTIVITY).json()["items"]
    changed = {e["text"]: e["details"] for e in items}
    assert changed["changed the setting “NextBanyan fee cap per campaign”"] == [
        {"label": "Change", "old": "₹1,500", "value": "₹1,000"}
    ]
    assert changed["changed their name or phone"] == [
        {"label": "Phone", "old": "—", "value": "9876543210"}
    ]
    assert changed["changed Raj K's name or phone"] == [
        {"label": "Name", "old": "Raj", "value": "Raj K"}
    ]
    links = [e["link"] for e in items]
    assert links[2:5] == [
        f"/app/deals/{w.deal.id}",
        f"/admin/campaigns/{w.campaign.id}",
        f"/admin/businesses/{w.business.id}",
    ]


def test_filters(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    w = offer_world(db, make_user, title="Dinner")
    asha = make_user(Role.admin, full_name="Asha")
    admin = client_for(asha)
    bill = make_redemption(db, w.deal, w.branch, w.staff, status=RedemptionStatus.pending)
    rows: list[tuple[User | None, str, str, Any, dict[str, Any]]] = [
        (w.owner, "campaign.updated", "campaign", w.campaign.id, {}),
        (w.influencer_user, "deal.accepted", "deal", w.deal.id, {}),
        (None, "redemption.verified", "redemption", bill.id, {}),
        (asha, "influencer.verified", "influencer_profile", w.influencer.id, {}),
        (w.staff, "user.logged_in", "user", w.staff.id, {"device": "Chrome on Android"}),
    ]
    for actor, action, kind, id_, data in rows:
        audit.record(
            db,
            actor_id=actor.id if actor else None,
            action=action,
            entity_type=kind,
            entity_id=id_,
            data=data,
        )
        db.commit()
    campaign = "Mona Owner changed the campaign Dinner"
    deal = "Raj accepted the deal of @foodieraj in Dinner"
    counted = "NextBanyan counted a ₹600 bill at Café Mocha Chandanagar: the time for a refund "
    counted += "is over"
    approved = "Asha approved @foodieraj"
    login = "Sam Cashier logged in (Chrome on Android)"

    def said(**params: Any) -> set[str]:
        return set(_said(admin, **params))

    assert said() == {campaign, deal, counted, approved, login}
    assert said(area="local") == {campaign, deal}
    assert said(area="bills") == {counted}
    assert said(by="team") == {approved}
    assert said(by="people") == {campaign, deal, login}
    assert said(by="system") == {counted}
    assert said(user_id=w.staff.id) == {login}
    assert said(business_id=w.business.id) == {campaign, deal, counted}
    assert said(creator_id=w.influencer.id) == {deal, counted, approved}
    assert said(q="dinner") == {campaign, deal}
    assert said(q="@foodie") == {deal, approved}
    assert said(q="cashier") == {login}
    assert said(q=bill.code.code) == {counted}
    assert said(q="100%") == set()  # not a wildcard
    today = clock.to_ist(clock.now()).date()
    assert len(said(start=today, end=today)) == 5
    assert said(end=today - timedelta(days=1)) == set()
    assert said(area="local", by="team") == set()
    assert admin.get(ACTIVITY, params={"area": "nope"}).status_code == 422


def test_what_an_admin_did_in_an_opened_account(
    db: Session, make_user: MakeUser, client: TestClient, client_for: ClientFor
) -> None:
    raj = make_user(Role.influencer, full_name="Raj")
    asha = make_user(Role.admin, email="asha@example.com", full_name="Asha")
    login = {"email": "asha@example.com", "password": "correct-horse-42"}
    assert client.post("/api/v1/auth/login", json=login).status_code == 200
    assert client.post(f"/api/v1/admin/users/{raj.id}/open").status_code == 200
    client.patch("/api/v1/auth/me", json={"phone": "9876543210"})
    admin = client_for(asha)
    [entry, *_] = admin.get(ACTIVITY, params={"user_id": str(raj.id)}).json()["items"]
    assert (entry["who"], entry["for_name"], entry["by_team"]) == ("Asha", "Raj", True)
    assert entry["text"] == "changed Raj's name or phone"
    assert entry["actor_id"] == str(asha.id)


def test_download(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    sneaky = make_user(Role.influencer, full_name="=HYPERLINK(1)")
    client_for(sneaky).patch("/api/v1/auth/me", json={"phone": "9876543210"})
    res = client_for(make_user(Role.admin)).get(f"{ACTIVITY}/download.csv", params={"q": "98765"})
    assert res.status_code == 200, res.text
    assert "nextbanyan-activity-" in res.headers["content-disposition"]
    header, row = csv.reader(io.StringIO(res.text.removeprefix("\ufeff")))
    assert header[2:6] == ["Who", "In the account of", "What", "Details"]
    assert row[2:6] == [
        "'=HYPERLINK(1)",
        "",
        "changed their name or phone",
        "Phone: — → 9876543210",
    ]


@pytest.mark.parametrize("text", activity.TEXT.values())
def test_templates_are_well_formed(text: str) -> None:
    assert text.count("[") == text.count("]") and text.count("{") == text.count("}")
    assert activity._fill(text, {"it": "X", "its": "X's"}).strip() == activity._fill(
        text, {"it": "X", "its": "X's"}
    )


def test_every_area_has_actions() -> None:
    used = {activity.area_of(key) for key in activity.TEXT}
    assert used == set(activity.AREAS)
    for key in activity.TEXT:
        assert key.startswith(tuple(p for ps in activity.AREAS.values() for p in ps)), key


def test_days_are_indian_days() -> None:
    assert clock.ist_midnight(date(2026, 12, 29)).isoformat() == "2026-12-28T18:30:00+00:00"
