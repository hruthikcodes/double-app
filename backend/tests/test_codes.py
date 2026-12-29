import re
from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.security import hmac_hash
from app.models import OfferCode
from app.models.enums import CampaignStatus, DealStatus, RedemptionStatus
from app.services import codes
from tests.conftest import ClientFor, MakeUser
from tests.factories import make_redemption
from tests.scenario import offer_world

CODE_RE = re.compile(r"^NXB-[23456789ABCDEFGHJKMNPQRSTVWXYZ]{6}$")


def test_generate_and_normalize_codes() -> None:
    for _ in range(200):
        code = codes.generate_code()
        assert CODE_RE.match(code), code
        assert not set(code[4:]) & set("01OIL")
    assert codes.normalize_code("nxb-7kq2mx") == "NXB-7KQ2MX"
    assert codes.normalize_code(" NXB 7KQ 2MX ") == "NXB-7KQ2MX"
    assert codes.normalize_code("7kq2mx") == "NXB-7KQ2MX"
    assert codes.normalize_code("DBL-7KQ2MX") == "NXB-7KQ2MX"  # issued before the rename
    assert codes.normalize_code("NXB-7KQ2M0") is None  # 0 is never used
    assert codes.normalize_code("NXB-7KQ2M") is None
    assert codes.normalize_code("") is None


def test_offer_page_is_public_and_hides_money(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    w = offer_world(db, make_user)
    r = client_for(None).get(f"/api/v1/offers/{w.slug}")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["offer_text"] == "Free coffee with lunch"
    assert body["business"]["name"] == "Café Mocha"
    assert body["branches"][0]["locality_name"] == "Chandanagar"
    assert body["branches"][0]["city_name"] == "Hyderabad"
    assert body["influencer"]["handle"] == "foodieraj"
    assert body["available"] is True and body["message"] is None
    assert "commission" not in r.text and "budget" not in r.text
    assert client_for(None).get("/api/v1/offers/nope").status_code == 404


def test_issue_code(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    w = offer_world(db, make_user)
    c = client_for(None)
    r = c.post(f"/api/v1/offers/{w.slug}/codes", json={}, headers={"user-agent": "PhoneBrowser"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert CODE_RE.match(body["code"])
    assert body["status"] == "issued"
    row = db.scalar(select(OfferCode).where(OfferCode.code == body["code"]))
    assert row is not None
    assert row.expires_at - row.issued_at == timedelta(hours=72)
    # Only keyed hashes are stored, never the raw IP or user agent.
    assert row.ip_hash == hmac_hash("testclient", "ip")
    assert row.ua_hash == hmac_hash("PhoneBrowser", "ua")
    assert row.phone_hash is None

    # Status lookup (used when the page reloads the code from localStorage).
    s = c.get(f"/api/v1/offers/{w.slug}/codes/{body['code'].lower()}")
    assert s.json()["status"] == "issued"
    clock.advance(timedelta(hours=73))
    assert c.get(f"/api/v1/offers/{w.slug}/codes/{body['code']}").json()["status"] == "expired"
    assert c.get(f"/api/v1/offers/{w.slug}/codes/NXB-ZZZZZZ").status_code == 404


def test_expiry_never_outlives_the_campaign(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    ends = clock.now() + timedelta(hours=5)
    w = offer_world(db, make_user, ends_at=ends)
    r = client_for(None).post(f"/api/v1/offers/{w.slug}/codes", json={})
    assert r.status_code == 201
    row = db.scalar(select(OfferCode).where(OfferCode.code == r.json()["code"]))
    assert row is not None and row.expires_at == ends


def test_phone_required(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    w = offer_world(db, make_user, require_phone=True)
    c = client_for(None)
    url = f"/api/v1/offers/{w.slug}/codes"
    assert c.get(f"/api/v1/offers/{w.slug}").json()["require_phone"] is True
    r = c.post(url, json={})
    assert (r.status_code, r.json()["error"]["code"]) == (422, "phone_required")
    r = c.post(url, json={"phone": "12345"})
    assert (r.status_code, r.json()["error"]["code"]) == (422, "invalid_phone")
    r = c.post(url, json={"phone": "98765 43210"})
    assert r.status_code == 201
    row = db.scalar(select(OfferCode).where(OfferCode.code == r.json()["code"]))
    assert row is not None
    assert row.phone_hash == hmac_hash("9876543210", "phone")
    assert "9876543210" not in (row.phone_hash or "")
    # One active code per phone per deal (formatting doesn't matter).
    r = c.post(url, json={"phone": "+91 98765-43210"})
    assert (r.status_code, r.json()["error"]["code"]) == (409, "phone_has_code")
    assert c.post(url, json={"phone": "9123456780"}).status_code == 201


def test_ip_rate_limit(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    w = offer_world(db, make_user)
    c = client_for(None)
    url = f"/api/v1/offers/{w.slug}/codes"
    for _ in range(5):
        assert c.post(url, json={}).status_code == 201
    r = c.post(url, json={})
    assert (r.status_code, r.json()["error"]["code"]) == (429, "too_many_codes")
    clock.advance(timedelta(minutes=61))
    assert c.post(url, json={}).status_code == 201


def test_per_deal_rate_limit(
    db: Session, make_user: MakeUser, client_for: ClientFor, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "code_deal_limit_per_hour", 2)
    w = offer_world(db, make_user)
    url = f"/api/v1/offers/{w.slug}/codes"
    app_client = client_for(None)
    assert app_client.post(url, json={}).status_code == 201
    assert app_client.post(url, json={}).status_code == 201
    r = app_client.post(url, json={})
    assert (r.status_code, r.json()["error"]["code"]) == (429, "offer_busy")


def test_collision_retry(
    db: Session, make_user: MakeUser, client_for: ClientFor, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = offer_world(db, make_user)
    c = client_for(None)
    first = c.post(f"/api/v1/offers/{w.slug}/codes", json={}).json()["code"]
    sequence = iter([first, first, "NXB-NEWONE"])
    monkeypatch.setattr(codes, "generate_code", lambda: next(sequence))
    r = c.post(f"/api/v1/offers/{w.slug}/codes", json={})
    assert r.status_code == 201, r.text
    assert r.json()["code"] == "NXB-NEWONE"


def _blocked(c, slug: str) -> tuple[str | None, int, str | None]:
    page = c.get(f"/api/v1/offers/{slug}").json()
    r = c.post(f"/api/v1/offers/{slug}/codes", json={})
    reason = r.json()["error"]["details"].get("reason") if r.status_code == 409 else None
    assert page["available"] is (r.status_code == 201)
    return page["unavailable_reason"], r.status_code, reason


def test_offer_ended_states(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    w = offer_world(db, make_user)
    c = client_for(None)

    w.campaign.status = CampaignStatus.paused
    db.commit()
    assert _blocked(c, w.slug) == ("paused", 409, "paused")
    page = c.get(f"/api/v1/offers/{w.slug}").json()
    assert page["message"] == "This offer is paused right now."

    w.campaign.status = CampaignStatus.active
    db.commit()
    clock.advance(timedelta(days=31))
    assert _blocked(c, w.slug) == ("ended", 409, "ended")
    clock.reset()

    w.deal.status = DealStatus.ended
    db.commit()
    assert _blocked(c, w.slug) == ("deal_not_active", 409, "deal_not_active")


def test_budget_and_max_redemptions_pause_issuing(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    # Budget: ₹100 of commission. Two ₹600 bills at 12% = ₹144 ≥ ₹100.
    w = offer_world(db, make_user, budget_paise=10000)
    c = client_for(None)
    make_redemption(db, w.deal, w.branch, w.staff)
    assert c.post(f"/api/v1/offers/{w.slug}/codes", json={}).status_code == 201
    make_redemption(db, w.deal, w.branch, w.staff)
    assert _blocked(c, w.slug)[0] == "budget_reached"

    # Refunded bills don't use up the budget.
    from app.models import Redemption

    for r in db.scalars(select(Redemption)):
        r.status = RedemptionStatus.refunded
    db.commit()
    assert c.get(f"/api/v1/offers/{w.slug}").json()["available"] is True


def test_max_redemptions_counts_outstanding_codes(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    w = offer_world(db, make_user, max_redemptions=2)
    c = client_for(None)
    url = f"/api/v1/offers/{w.slug}/codes"
    assert c.post(url, json={}).status_code == 201
    assert c.post(url, json={}).status_code == 201
    assert _blocked(c, w.slug)[0] == "max_redemptions"
    # Once outstanding codes expire, the slots free up again.
    clock.advance(timedelta(hours=73))
    assert c.get(f"/api/v1/offers/{w.slug}").json()["available"] is True


def test_deal_budget(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    w = offer_world(db, make_user)
    w.deal.budget_paise = 7000
    db.commit()
    make_redemption(db, w.deal, w.branch, w.staff)  # ₹72 commission ≥ ₹70 deal budget
    assert _blocked(client_for(None), w.slug)[0] == "deal_budget_reached"
