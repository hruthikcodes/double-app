"""Launch Campaign bookings end to end: offers, replacements, drafts, posts, clicks, bonuses,
payments and disputes (LocalPulse brief §4, §6, §9)."""

from datetime import timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.models import Business, LaunchBooking, LaunchClick, Notification
from app.models.enums import BusinessCategory, Role
from app.services import launch_bookings
from app.services.launch_matching import page_records
from tests.conftest import ClientFor, MakeUser, login_as
from tests.factories import PNG_BYTES, launch_payload, make_page

IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) Instagram 350.0"
POST_URL = "https://www.instagram.com/p/C9xYz12AbCd/"
DAY = timedelta(days=1)


def _types(db: Session, user_id: object) -> list[str]:
    db.expire_all()
    return list(
        db.scalars(
            select(Notification.type)
            .where(Notification.user_id == user_id)
            .order_by(Notification.created_at)
        )
    )


def _setup(
    db: Session,
    make_user: MakeUser,
    client_for: ClientFor,
    *,
    pages: int = 2,
    pages_needed: int = 1,
    bonus_paise: int = 50_000,
    **overrides: Any,
) -> dict[str, Any]:
    admin = make_user(Role.admin)
    owner = make_user(Role.business_owner, full_name="Priya PR")
    db.add(
        Business(owner_user_id=owner.id, name="Sunrise Pictures", category=BusinessCategory.film)
    )
    db.commit()
    users = [make_user(Role.influencer, full_name=f"Page {i}") for i in range(pages)]
    # Page 0 has the most local audience, so the matcher asks it first.
    profiles = [
        make_page(db, u, f"page{i}", cities={"Hyderabad": 8000 - 1000 * i})
        for i, u in enumerate(users)
    ]
    brand = client_for(owner)
    body = launch_payload(
        lines=[
            {
                "wave": 0,
                "account_type": "meme_page",
                "pages_needed": pages_needed,
                "base_paise": 350_000,
                "bonus_paise": bonus_paise,
            }
        ],
        **overrides,
    )
    res = brand.post("/api/v1/launch/campaigns", json=body)
    assert res.status_code == 201, res.text
    cid = res.json()["id"]
    res = brand.post(f"/api/v1/launch/campaigns/{cid}/launch", json={"accept_declarations": True})
    assert res.status_code == 200, res.text
    return {
        "admin": admin,
        "owner": owner,
        "brand": brand,
        "ops": client_for(admin),
        "users": users,
        "pages": [client_for(u) for u in users],
        "profiles": profiles,
        "cid": cid,
    }


def _advance(s: dict[str, Any], delta: timedelta) -> None:
    """Move the clock, then give every client a fresh access cookie (they last 15 minutes)."""
    clock.advance(delta)
    login_as(s["brand"], s["owner"])
    login_as(s["ops"], s["admin"])
    for client, user in zip(s["pages"], s["users"], strict=True):
        login_as(client, user)


def _booking(db: Session, cid: str, page: Any) -> LaunchBooking:
    db.expire_all()
    booking = db.scalar(
        select(LaunchBooking).where(
            LaunchBooking.campaign_id == cid, LaunchBooking.influencer_id == page.id
        )
    )
    assert booking is not None
    return booking


def _draft(
    client: TestClient,
    bid: object,
    caption: str = "#ad The group chat that takes three days to pick a showtime 🍿",
) -> Any:
    return client.post(
        f"/api/v1/launch/bookings/{bid}/submissions",
        data={"caption": caption},
        files=[("files", ("meme.png", PNG_BYTES, "image/png"))],
    )


def _to_published(db: Session, s: dict[str, Any], i: int = 0) -> str:
    """Accept → draft → approve → advance into the window → post. Returns the booking id."""
    bid = str(_booking(db, s["cid"], s["profiles"][i]).id)
    page = s["pages"][i]
    assert page.post(f"/api/v1/launch/bookings/{bid}/accept").status_code == 200
    assert _draft(page, bid).status_code == 200
    assert (
        s["brand"]
        .post(f"/api/v1/launch/bookings/{bid}/review", json={"decision": "approve"})
        .status_code
        == 200
    )
    _advance(s, 2 * DAY)
    res = page.post(f"/api/v1/launch/bookings/{bid}/publish", json={"post_url": POST_URL})
    assert res.status_code == 200, res.text
    return bid


def _visit(app: FastAPI, code_url: str, *, ua: str = IPHONE, visitor: str | None = None) -> Any:
    c = TestClient(app)
    if visitor:
        c.cookies.set("dbl_vid", visitor)
    path = urlsplit(code_url).path  # /r/<code>
    return c.get(f"/api/v1{path}", headers={"user-agent": ua}, follow_redirects=False)


def test_full_booking_flow(
    app: FastAPI, db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    s = _setup(db, make_user, client_for, bonus_threshold=3)
    p0, p1 = s["pages"]
    brand, ops = s["brand"], s["ops"]

    # Page 0 sees the offer, with the terms shown before accepting (brief §4).
    offers = p0.get("/api/v1/launch/bookings?view=offers").json()
    assert offers["total"] == 1
    offer = offers["items"][0]
    assert (offer["base_paise"], offer["bonus_paise"], offer["max_earnings_paise"]) == (
        350_000,
        50_000,
        400_000,
    )
    assert offer["payment_terms"].startswith("Base fee within 48 hours of verification")
    assert (
        offer["campaign"]["bonus_condition"]
        == "3 valid ticket-link clicks in 24 hours after posting"
    )
    assert offer["awaiting"] == "page" and offer["tracking_url"] is None
    assert offer["match_score"] is None  # pages don't see their ranking score
    assert p1.get("/api/v1/launch/bookings").json()["total"] == 0

    # Page 0 declines: NextBanyan offers the slot to the next best page.
    b0 = offer["id"]
    res = p0.post(f"/api/v1/launch/bookings/{b0}/decline", json={"reason": "Booked that weekend"})
    assert res.status_code == 200 and res.json()["status"] == "declined"
    assert "launch_declined" in _types(db, s["owner"].id)
    replacement = p1.get("/api/v1/launch/bookings?view=offers").json()["items"][0]
    assert replacement["source"] == "replacement"
    bid = replacement["id"]

    # Accept: a tracking link appears.
    res = p1.post(f"/api/v1/launch/bookings/{bid}/accept")
    assert res.status_code == 200, res.text
    booking = res.json()
    assert booking["status"] == "accepted" and booking["tracking_url"].startswith(
        "http://testserver/r/"
    )
    assert "launch_accepted" in _types(db, s["owner"].id)
    assert p1.post(f"/api/v1/launch/bookings/{bid}/accept").status_code == 409

    # Drafts must be labelled as ads (ASCI) and carry the meme or a link.
    res = _draft(p1, bid, caption="The group chat that takes three days to pick a showtime")
    assert res.status_code == 422 and res.json()["error"]["code"] == "missing_disclosure"
    res = p1.post(f"/api/v1/launch/bookings/{bid}/submissions", data={"caption": "#ad hi"})
    assert res.status_code == 422
    res = _draft(p1, bid)
    assert res.status_code == 200, res.text
    detail = res.json()
    assert detail["status"] == "submitted" and detail["awaiting"] == "brand"
    sub_id = detail["submissions"][0]["id"]
    assert detail["submissions"][0]["media_count"] == 1
    assert "launch_draft" in _types(db, s["owner"].id)
    media = f"/api/v1/launch/submissions/{sub_id}/media/0"
    assert brand.get(media).status_code == 200 and p1.get(media).status_code == 200
    assert p0.get(media).status_code == 403
    assert brand.get(f"/api/v1/launch/submissions/{sub_id}/media/5").status_code == 404

    # Changes need feedback; the page resubmits; the brand approves.
    assert (
        brand.post(
            f"/api/v1/launch/bookings/{bid}/review", json={"decision": "changes"}
        ).status_code
        == 422
    )
    res = brand.post(
        f"/api/v1/launch/bookings/{bid}/review",
        json={"decision": "changes", "feedback": "Use the new release date"},
    )
    assert res.json()["status"] == "changes_requested"
    assert "launch_changes" in _types(db, s["users"][1].id)
    assert (
        p1.post(f"/api/v1/launch/bookings/{bid}/review", json={"decision": "approve"}).status_code
        == 403
    )
    assert _draft(p1, bid).json()["submissions"][-1]["version"] == 2
    res = brand.post(f"/api/v1/launch/bookings/{bid}/review", json={"decision": "approve"})
    assert res.json()["status"] == "approved" and res.json()["awaiting"] == "page"
    assert "launch_approved" in _types(db, s["users"][1].id)

    # Posting early is blocked; once the window opens a real post link is required.
    res = p1.post(f"/api/v1/launch/bookings/{bid}/publish", json={"post_url": POST_URL})
    assert res.status_code == 409 and res.json()["error"]["code"] == "window_not_open"
    _advance(s, 2 * DAY)
    res = p1.post(
        f"/api/v1/launch/bookings/{bid}/publish", json={"post_url": "https://example.com/x"}
    )
    assert res.status_code == 422
    res = p1.post(f"/api/v1/launch/bookings/{bid}/publish", json={"post_url": POST_URL})
    assert res.status_code == 200 and res.json()["status"] == "published"
    assert "launch_published" in _types(db, s["admin"].id)

    # Only NextBanyan verifies delivery; the base fee is then due within 48 hours.
    assert brand.post(f"/api/v1/launch/bookings/{bid}/verify").status_code == 403
    res = ops.post(f"/api/v1/launch/bookings/{bid}/verify")
    assert res.status_code == 200, res.text
    verified = res.json()
    assert verified["status"] == "verified" and verified["bonus_status"] == "pending"
    assert verified["payout_due_at"] is not None and verified["awaiting"] == "double"

    # Tracking link: UTM-tagged redirect; bots and repeat visitors don't count.
    link = verified["tracking_url"]
    res = _visit(app, link, visitor="visitor-a")
    assert res.status_code == 302
    target = urlsplit(res.headers["location"])
    assert target.netloc == "tickets.example.com"
    tags = parse_qs(target.query)
    assert tags["utm_source"] == ["nextbanyan"] and tags["utm_content"] == ["page1"]
    assert _visit(app, link, visitor="visitor-a").status_code == 302  # duplicate
    assert _visit(app, link, ua="facebookexternalhit/1.1").status_code == 302  # bot
    fresh = _visit(app, link, ua=IPHONE + " fresh")
    assert "dbl_vid" in fresh.headers.get("set-cookie", "")
    _visit(app, link, visitor="visitor-b")
    db.expire_all()
    reasons = sorted(str(c.reason) for c in db.scalars(select(LaunchClick)))
    assert reasons == ["None", "None", "None", "bot", "duplicate"]
    assert brand.get(f"/api/v1/launch/bookings/{bid}").json()["valid_clicks"] == 3

    # After the 24-hour window the hourly job decides the bonus: 3 valid clicks → earned.
    _advance(s, DAY + timedelta(minutes=1))
    assert launch_bookings.settle_due_bonuses(db) == 1
    db.commit()
    done = p1.get(f"/api/v1/launch/bookings/{bid}").json()
    assert done["bonus_status"] == "earned" and done["status"] == "completed"
    assert "launch_bonus" in _types(db, s["users"][1].id)

    # NextBanyan pays the page and records it; the page confirms.
    pay = {"kind": "base", "amount_paise": 350_000, "reference": "UPI 4211"}
    assert brand.post(f"/api/v1/launch/bookings/{bid}/payouts", json=pay).status_code == 403
    res = ops.post(f"/api/v1/launch/bookings/{bid}/payouts", json=pay)
    assert res.status_code == 201, res.text
    payout_id = res.json()["id"]
    assert (
        ops.post(f"/api/v1/launch/bookings/{bid}/payouts", json=pay).json()["error"]["code"]
        == "already_paid"
    )
    too_much = {"kind": "bonus", "amount_paise": 60_000, "reference": "UPI 4212"}
    assert ops.post(f"/api/v1/launch/bookings/{bid}/payouts", json=too_much).status_code == 422
    assert (
        ops.post(
            f"/api/v1/launch/bookings/{bid}/payouts", json=too_much | {"amount_paise": 50_000}
        ).status_code
        == 201
    )
    assert "launch_paid" in _types(db, s["users"][1].id)
    assert p0.post(f"/api/v1/launch/payouts/{payout_id}/confirm").status_code == 403
    res = p1.post(f"/api/v1/launch/payouts/{payout_id}/confirm")
    assert res.status_code == 200 and res.json()["confirmed_at"] is not None

    detail = p1.get(f"/api/v1/launch/bookings/{bid}").json()
    assert (detail["base_paid_paise"], detail["bonus_paid_paise"]) == (350_000, 50_000)
    assert detail["awaiting"] is None
    steps = [t["action"] for t in detail["timeline"]]
    for step in (
        "Offer sent",
        "Offer accepted",
        "Draft sent",
        "Changes requested",
        "Draft approved",
        "Post link added",
        "Post verified",
        "Bonus earned",
        "Base fee paid",
        "Bonus paid",
        "Payment confirmed by the page",
    ):
        assert step in steps, step

    # The brand owes only for delivered work: ₹4,000 + 20% fee = ₹5,000 of the ₹50,000 cap.
    campaign = brand.get(f"/api/v1/launch/campaigns/{s['cid']}").json()
    spend = campaign["spend"]
    assert (
        spend["earned_creator_paise"],
        spend["earned_fee_paise"],
        spend["earned_total_paise"],
    ) == (
        400_000,
        100_000,
        500_000,
    )
    assert spend["paid_out_paise"] == 400_000

    # Funding and refund of the unspent budget.
    fund = {"kind": "funding", "amount_paise": 5_000_000, "reference": "NEFT 9981"}
    assert brand.post(f"/api/v1/launch/campaigns/{s['cid']}/ledger", json=fund).status_code == 403
    assert ops.post(f"/api/v1/launch/campaigns/{s['cid']}/ledger", json=fund).status_code == 201
    assert "launch_funding" in _types(db, s["owner"].id)
    res = brand.post(f"/api/v1/launch/campaigns/{s['cid']}/complete")
    assert res.status_code == 200 and res.json()["status"] == "completed"
    assert res.json()["spend"]["balance_paise"] == 4_500_000
    assert "launch_refund_due" in _types(db, s["admin"].id)
    refund = {"kind": "refund", "amount_paise": 4_600_000, "reference": "NEFT 9990"}
    res = ops.post(f"/api/v1/launch/campaigns/{s['cid']}/ledger", json=refund)
    assert res.json()["error"]["code"] == "refund_too_large"
    res = ops.post(
        f"/api/v1/launch/campaigns/{s['cid']}/ledger", json=refund | {"amount_paise": 4_500_000}
    )
    assert res.status_code == 201
    final = brand.get(f"/api/v1/launch/campaigns/{s['cid']}").json()["spend"]
    assert (final["funded_paise"], final["refunded_paise"], final["balance_paise"]) == (
        500_000,
        4_500_000,
        0,
    )
    assert len(brand.get(f"/api/v1/launch/campaigns/{s['cid']}/ledger").json()) == 2


def test_offer_expiry_hands_the_slot_to_the_next_page(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    s = _setup(db, make_user, client_for)
    first = _booking(db, s["cid"], s["profiles"][0])
    assert first.status.value == "offered"
    _advance(s, timedelta(hours=25))
    assert launch_bookings.expire_offers(db) == 1
    db.commit()
    db.expire_all()
    assert _booking(db, s["cid"], s["profiles"][0]).status.value == "expired"
    nxt = _booking(db, s["cid"], s["profiles"][1])
    assert (nxt.status.value, nxt.source) == ("offered", "replacement")
    assert "launch_expired" in _types(db, s["users"][0].id)
    # Accepting an offer after its deadline is refused.
    _advance(s, timedelta(hours=25))
    res = s["pages"][1].post(f"/api/v1/launch/bookings/{nxt.id}/accept")
    assert res.status_code == 409


def test_withdraw_and_access(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    s = _setup(db, make_user, client_for)
    bid = _booking(db, s["cid"], s["profiles"][0]).id
    url = f"/api/v1/launch/bookings/{bid}"
    assert s["pages"][1].get(url).status_code == 403
    assert client_for(make_user(Role.business_staff)).get(url).status_code == 403
    assert client_for(make_user(Role.business_owner)).get(url).status_code == 403
    assert s["brand"].get(url).status_code == 200 and s["ops"].get(url).status_code == 200
    assert s["pages"][0].post(f"{url}/withdraw").status_code == 403
    res = s["brand"].post(f"{url}/withdraw")
    assert res.status_code == 200 and res.json()["status"] == "withdrawn"
    assert "launch_withdrawn" in _types(db, s["users"][0].id)
    assert s["pages"][0].post(f"{url}/accept").status_code == 409


def test_conversion_bonus_confirmed_by_the_brand(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    s = _setup(
        db,
        make_user,
        client_for,
        industry="automobile",
        bonus_metric="conversions",
        bonus_threshold=2,
        bonus_window_hours=168,
        result_label="confirmed test drives",
    )
    bid = _to_published(db, s)
    s["ops"].post(f"/api/v1/launch/bookings/{bid}/verify")
    detail = s["brand"].get(f"/api/v1/launch/bookings/{bid}").json()
    assert detail["awaiting"] == "double"  # base fee first
    s["ops"].post(
        f"/api/v1/launch/bookings/{bid}/payouts",
        json={"kind": "base", "amount_paise": 350_000, "reference": "UPI 1"},
    )
    assert s["brand"].get(f"/api/v1/launch/bookings/{bid}").json()["awaiting"] == "brand"
    url = f"/api/v1/launch/bookings/{bid}/conversions"
    assert s["pages"][0].post(url, json={"conversions": 5}).status_code == 403
    res = s["brand"].post(url, json={"conversions": 1})
    assert res.json()["bonus_status"] == "pending" and res.json()["status"] == "verified"
    res = s["brand"].post(url, json={"conversions": 2})
    assert res.json()["bonus_status"] == "earned" and res.json()["status"] == "completed"


def test_conversion_bonus_missed_when_nothing_reported(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    s = _setup(db, make_user, client_for, bonus_metric="conversions", bonus_threshold=2)
    bid = _to_published(db, s)
    s["ops"].post(f"/api/v1/launch/bookings/{bid}/verify")
    _advance(s, DAY)
    assert launch_bookings.settle_due_bonuses(db) == 0  # the brand still has time to report
    _advance(s, timedelta(hours=73))
    assert launch_bookings.settle_due_bonuses(db) == 1
    db.commit()
    res = s["pages"][0].get(f"/api/v1/launch/bookings/{bid}").json()
    assert res["bonus_status"] == "missed" and res["status"] == "completed"
    assert "launch_bonus_missed" in _types(db, s["users"][0].id)


def test_suspicious_clicks_hold_the_bonus(
    app: FastAPI, db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    s = _setup(db, make_user, client_for, bonus_threshold=20)
    bid = _to_published(db, s)
    link = s["ops"].post(f"/api/v1/launch/bookings/{bid}/verify").json()["tracking_url"]
    for i in range(25):  # one IP, many "visitors": the burst limit stops it at 20
        _visit(app, link, visitor=f"v{i}")
    db.expire_all()
    reasons = [c.reason for c in db.scalars(select(LaunchClick))]
    assert reasons.count(None) == 20 and reasons.count("burst") == 5
    _advance(s, DAY + timedelta(minutes=1))
    launch_bookings.settle_due_bonuses(db)
    db.commit()
    admin_view = s["ops"].get(f"/api/v1/launch/bookings/{bid}").json()
    assert admin_view["bonus_status"] == "held"
    assert "single_source" in admin_view["flag_reasons"]
    assert s["pages"][0].get(f"/api/v1/launch/bookings/{bid}").json()["flag_reasons"] == []
    assert "launch_bonus_held" in _types(db, s["admin"].id)
    assert (
        s["brand"].post(f"/api/v1/launch/bookings/{bid}/bonus", json={"earned": True}).status_code
        == 403
    )
    res = s["ops"].post(
        f"/api/v1/launch/bookings/{bid}/bonus",
        json={"earned": False, "note": "One office network"},
    )
    assert res.json()["bonus_status"] == "missed" and res.json()["status"] == "completed"


def test_clicks_before_posting_dont_count(
    app: FastAPI, db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    s = _setup(db, make_user, client_for)
    bid = _booking(db, s["cid"], s["profiles"][0]).id
    link = s["pages"][0].post(f"/api/v1/launch/bookings/{bid}/accept").json()["tracking_url"]
    _visit(app, link, visitor="early")
    db.expire_all()
    assert [c.reason for c in db.scalars(select(LaunchClick))] == ["not_live"]


def test_post_insights(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    s = _setup(db, make_user, client_for, bonus_paise=0, bonus_metric="none", bonus_threshold=None)
    # No bonus on this campaign: lines carry ₹0 bonus.
    bid = str(_booking(db, s["cid"], s["profiles"][0]).id)
    page, ops = s["pages"][0], s["ops"]
    url = f"/api/v1/launch/bookings/{bid}/metrics"
    files = {"file": ("insights.png", PNG_BYTES, "image/png")}
    assert page.post(url, data={"views": "100"}, files=files).status_code == 409  # not posted yet
    page.post(f"/api/v1/launch/bookings/{bid}/accept")
    _draft(page, bid)
    s["brand"].post(f"/api/v1/launch/bookings/{bid}/review", json={"decision": "approve"})
    _advance(s, 2 * DAY)
    page.post(f"/api/v1/launch/bookings/{bid}/publish", json={"post_url": POST_URL})
    res = ops.post(f"/api/v1/launch/bookings/{bid}/verify")
    assert res.json()["status"] == "completed"  # nothing left to decide without a bonus
    assert page.post(url, data={"views": "100"}).status_code == 422  # screenshot required
    res = page.post(
        url,
        data={"views": "900000", "reach": "800000", "shares": "4000", "likes": "30000"},
        files=files,
    )
    assert res.status_code == 200, res.text
    assert res.json()["metrics"]["reach"] == 800_000 and res.json()["metrics"]["has_screenshot"]
    assert res.json()["flag_reasons"] == []
    admin_view = ops.get(f"/api/v1/launch/bookings/{bid}").json()
    assert admin_view["flag_reasons"] == ["metrics_outlier"]  # reach > 3× followers
    assert s["brand"].get(f"/api/v1/launch/bookings/{bid}/insights").status_code == 200
    assert s["pages"][1].get(f"/api/v1/launch/bookings/{bid}/insights").status_code == 403
    confirm = f"/api/v1/launch/bookings/{bid}/metrics/confirm"
    assert s["brand"].post(confirm, json={}).status_code == 403
    res = ops.post(confirm, json={"reach": 300000})
    assert res.json()["metrics"]["reach"] == 300_000 and res.json()["metrics"]["confirmed_at"]
    assert page.post(url, data={"views": "1"}, files=files).status_code == 409


def test_disputes(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    s = _setup(db, make_user, client_for)
    bid = _booking(db, s["cid"], s["profiles"][0]).id
    url = f"/api/v1/launch/bookings/{bid}/dispute"
    assert s["pages"][0].post(url, json={"reason": "x"}).status_code == 409  # not accepted yet
    s["pages"][0].post(f"/api/v1/launch/bookings/{bid}/accept")
    res = s["pages"][0].post(url, json={"reason": "The brand keeps changing the brief"})
    assert res.status_code == 200 and res.json()["dispute"]["raised_by"] == "page"
    assert "launch_dispute" in _types(db, s["admin"].id)
    assert "launch_dispute" in _types(db, s["owner"].id)
    assert s["brand"].post(url, json={"reason": "No"}).json()["error"]["code"] == "dispute_open"
    resolve = f"{url}/resolve"
    assert s["brand"].post(resolve, json={"resolution": "x"}).status_code == 403
    res = s["ops"].post(
        resolve,
        json={"resolution": "Brief changed after acceptance; released", "cancel_booking": True},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "cancelled" and body["dispute"]["resolved_at"] is not None
    # The slot goes to the next page.
    assert _booking(db, s["cid"], s["profiles"][1]).status.value == "offered"


def test_window_reminder_and_campaign_cancel(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    s = _setup(db, make_user, client_for, pages=2, pages_needed=2)
    b0 = str(_booking(db, s["cid"], s["profiles"][0]).id)
    b1 = str(_booking(db, s["cid"], s["profiles"][1]).id)
    for page, bid in ((s["pages"][0], b0), (s["pages"][1], b1)):
        page.post(f"/api/v1/launch/bookings/{bid}/accept")
    _draft(s["pages"][0], b0)
    s["brand"].post(f"/api/v1/launch/bookings/{b0}/review", json={"decision": "approve"})
    _advance(s, 2 * DAY + timedelta(minutes=5))
    assert launch_bookings.send_window_reminders(db) == 1
    assert launch_bookings.send_window_reminders(db) == 0  # once only
    db.commit()
    assert "launch_window_open" in _types(db, s["users"][0].id)

    res = s["brand"].post(f"/api/v1/launch/campaigns/{s['cid']}/complete")
    assert res.status_code == 409 and res.json()["error"]["code"] == "bookings_in_progress"
    res = s["brand"].post(f"/api/v1/launch/campaigns/{s['cid']}/cancel")
    assert res.status_code == 200 and res.json()["counts"]["cancelled"] == 2
    assert "launch_cancelled" in _types(db, s["users"][1].id)
    assert (
        s["pages"][0]
        .post(f"/api/v1/launch/bookings/{b0}/publish", json={"post_url": POST_URL})
        .status_code
        == 409
    )


def test_admin_cancels_a_page_that_wont_deliver(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    s = _setup(db, make_user, client_for)
    bid = _booking(db, s["cid"], s["profiles"][0]).id
    s["pages"][0].post(f"/api/v1/launch/bookings/{bid}/accept")
    url = f"/api/v1/launch/bookings/{bid}/cancel"
    assert s["brand"].post(url, json={"reason": "No draft"}).status_code == 403
    res = s["ops"].post(url, json={"reason": "No draft after three reminders"})
    assert (
        res.status_code == 200 and res.json()["cancel_reason"] == "No draft after three reminders"
    )
    assert _booking(db, s["cid"], s["profiles"][1]).status.value == "offered"
    # The dropped booking counts against page 0's delivery record in matching.
    db.expire_all()
    page0 = s["profiles"][0].id
    assert page_records(db, [page0])[page0].dropped == 1
