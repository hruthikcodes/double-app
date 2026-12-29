"""Meme designers (LocalPulse brief §7③): portfolios, matching, designs the campaign's pages post,
and separate earnings. The money example is the brief's: ₹500 design + ₹2,500 post → ₹3,750."""

from datetime import timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.models import Business, InfluencerProfile, Notification, PortfolioImage, User
from app.models.enums import BusinessCategory, Role, VerificationStatus
from app.services.launch_fees import PlanLine, plan_totals
from tests.conftest import ClientFor, MakeUser
from tests.factories import (
    PNG_BYTES,
    campaign_payload,
    launch_payload,
    make_business,
    make_page,
    seen,
)
from tests.test_launch_bookings import _booking, _types

ME = "/api/v1/influencers/me"
DESIGNER = {
    "display_name": "Meme Shilpi",
    "handle": "meme.shilpi",
    "platform": "instagram",
    "account_type": "designer",
    "niches": ["comedy"],
    "follower_count": 0,
    "languages": ["telugu"],
    "rate_post_paise": 50_000,
}


def _upload(client: TestClient, n: int = 1) -> Any:
    files = [("files", (f"{i}.png", PNG_BYTES, "image/png")) for i in range(n)]
    return client.post(f"{ME}/portfolio", files=files)


def _designer(db: Session, make_user: MakeUser, handle: str, pieces: int = 3) -> InfluencerProfile:
    profile = make_page(
        db,
        make_user(Role.influencer),
        handle,
        account_type="designer",
        cities={},
        ages={},
        follower_count=0,
        median_reach=None,
        avg_shares=None,
        rate_post_paise=50_000,
    )
    profile.portfolio = [PortfolioImage(path=f"portfolio/{handle}/{i}.png") for i in range(pieces)]
    db.commit()
    return profile


def _lines(designs: int = 1, design_bonus: int = 0) -> list[dict[str, Any]]:
    return [
        {
            "account_type": "designer",
            "pages_needed": designs,
            "base_paise": 50_000,
            "bonus_paise": design_bonus,
        },
        {"account_type": "meme_page", "pages_needed": 1, "base_paise": 250_000},
    ]


def _brand(db: Session, make_user: MakeUser, client_for: ClientFor) -> TestClient:
    owner = make_user(Role.business_owner)
    db.add(Business(owner_user_id=owner.id, name="Sunrise", category=BusinessCategory.film))
    db.commit()
    return client_for(owner)


def test_the_briefs_example() -> None:
    plan = plan_totals([PlanLine(1, 50_000, 0, is_design=True), PlanLine(1, 250_000, 0)], 2000)
    assert (plan.pages, plan.designs) == (1, 1)
    assert (plan.design_paise, plan.base_paise, plan.fee_paise) == (50_000, 250_000, 75_000)
    assert plan.total_paise == 375_000


def test_portfolio_and_verification(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    admin, user = make_user(Role.admin), make_user(Role.influencer)
    ops, me, stranger = client_for(admin), client_for(user), client_for(None)
    profile = me.post(ME, json=DESIGNER).json()
    pid = profile["id"]
    verify = f"/api/v1/admin/influencers/{pid}/verification"

    # Three pieces are needed before the team is asked to look.
    assert _upload(me, 2).json()["submitted_at"] is None
    approve = {"status": "verified", "review_key": seen(ops, pid)}
    res = ops.post(verify, json=approve)
    assert (res.status_code, res.json()["error"]["code"]) == (409, "missing_portfolio")
    profile = _upload(me).json()
    assert profile["submitted_at"] and len(profile["portfolio"]) == 3
    assert "verification_requested" in _types(db, admin.id)

    # Nobody else sees the work until it's checked.
    image = f"/api/v1/influencers/{pid}/portfolio/{profile['portfolio'][0]['id']}"
    assert stranger.get(image).status_code == 404
    assert me.get(image).status_code == ops.get(image).status_code == 200
    assert ops.post(verify, json=approve).json()["error"]["code"] == "profile_changed"
    approve["review_key"] = seen(ops, pid)
    assert ops.post(verify, json=approve).status_code == 200
    assert stranger.get(image).headers["content-type"] == "image/png"
    public = stranger.get("/api/v1/public/influencers/meme.shilpi").json()
    assert public["account_type"] == "designer" and len(public["portfolio"]) == 3

    # Three stay while verified; new work is checked again; eight at most.
    res = me.delete(f"{ME}/portfolio/{profile['portfolio'][0]['id']}")
    assert (res.status_code, res.json()["error"]["code"]) == (409, "portfolio_minimum")
    assert _upload(me).json()["verification_status"] == "pending"
    assert stranger.get(image).status_code == 404
    res = me.delete(f"{ME}/portfolio/{profile['portfolio'][0]['id']}")
    assert res.status_code == 200 and len(res.json()["portfolio"]) == 3
    assert me.get(image).status_code == 404
    assert _upload(me, 6).json()["error"]["code"] == "portfolio_full"
    assert _upload(me, 5).status_code == 200

    # Pages show an audience instead.
    page = client_for(make_user(Role.influencer))
    page.post(ME, json=DESIGNER | {"handle": "a.page", "account_type": "meme_page"})
    assert _upload(page).status_code == 409


def test_a_design_from_offer_to_payment(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    ops = client_for(make_user(Role.admin))
    brand = _brand(db, make_user, client_for)
    shilpi = _designer(db, make_user, "meme.shilpi")
    page = make_page(db, make_user(Role.influencer), "page0")
    elsewhere = make_page(db, make_user(Role.influencer), "page1", account_type="city_page")
    body = launch_payload(bonus_metric="none", bonus_threshold=None, lines=_lines())
    cid = brand.post("/api/v1/launch/campaigns", json=body).json()["id"]
    res = brand.post(f"/api/v1/launch/campaigns/{cid}/launch", json={"accept_declarations": True})
    assert res.status_code == 200, res.text
    assert res.json()["plan"]["total_paise"] == 375_000

    # The designer's offer says what's wanted and by when. There's nothing to track.
    maker, poster, other = (client_for(db.get(User, p.user_id)) for p in (shilpi, page, elsewhere))
    offer = maker.get("/api/v1/launch/bookings").json()["items"][0]
    assert offer["is_design"] and offer["design_due_at"] == offer["wave"]["publish_from"]
    assert offer["payment_terms"].startswith("Your fee is paid within 48 hours")
    design = f"/api/v1/launch/bookings/{offer['id']}"
    assert maker.post(f"{design}/accept").json()["tracking_url"] is None
    post = f"/api/v1/launch/bookings/{_booking(db, cid, page).id}"
    assert poster.post(f"{post}/accept").status_code == 200

    # A design needs an image and the designer's word that it's theirs to give.
    url, png = f"{design}/submissions", [("files", ("m.png", PNG_BYTES, "image/png"))]
    assert maker.post(url, data={"confirm_rights": "true"}).status_code == 422
    assert maker.post(url, files=png).json()["error"]["code"] == "rights_not_confirmed"
    sent = maker.post(url, data={"confirm_rights": "true", "caption": "Day 3: no show"}, files=png)
    assert sent.status_code == 200, sent.text
    sid = sent.json()["submissions"][0]["id"]
    media = f"/api/v1/launch/submissions/{sid}/media/0"
    assert poster.get(media).status_code == 403  # not approved yet
    assert poster.get(post).json()["designs"] == []

    # Approval is the delivery: the fee is due and the wave's pages can use the design.
    done = brand.post(f"{design}/review", json={"decision": "approve"}).json()
    assert (done["status"], done["awaiting"]) == ("completed", "double")
    assert done["payout_due_at"] and done["timeline"][-1]["action"] == "Design approved"
    assert "launch_design_ready" in _types(db, page.user_id)
    assert poster.get(post).json()["designs"] == [
        {
            "submission_id": sid,
            "designer_handle": "meme.shilpi",
            "caption": "Day 3: no show",
            "media_count": 1,
        }
    ]
    assert poster.get(media).status_code == 200
    assert other.get(media).status_code == 403
    for step, data in (("publish", {"post_url": "https://x.example/1"}), ("conversions", None)):
        res = (maker if data else brand).post(f"{design}/{step}", json=data or {"conversions": 1})
        assert res.status_code == 409, step

    # The page posts it with its own caption; an ad label is still required.
    draft = {"caption": "Day 3: no show", "design_id": sid}
    res = poster.post(f"{post}/submissions", data=draft)
    assert res.json()["error"]["code"] == "missing_disclosure"
    wrong = {"caption": "#ad Day 3", "design_id": str(page.id)}
    assert poster.post(f"{post}/submissions", data=wrong).status_code == 422
    res = poster.post(f"{post}/submissions", data=draft | {"caption": "#ad Day 3: no show"})
    assert res.status_code == 200, res.text
    used = res.json()["submissions"][0]
    assert (used["designer_handle"], used["media_count"]) == ("meme.shilpi", 1)

    # Separate earnings, results and invoice lines.
    pay = {"kind": "base", "amount_paise": 50_000, "reference": "UPI 1"}
    assert ops.post(f"{design}/payouts", json=pay).status_code == 201
    earned = maker.get("/api/v1/launch/earnings").json()
    assert (earned["earned_paise"], earned["owed_paise"]) == (50_000, 0)
    report = brand.get(f"/api/v1/launch/campaigns/{cid}/report").json()
    assert report["pages_booked"] == 1 and [p["page"]["handle"] for p in report["pages"]] == [
        "page0"
    ]
    assert [(d["used_by"], d["cost_paise"]) for d in report["designs"]] == [(1, 62_500)]
    invoice = ops.post("/api/v1/admin/invoices", json={"launch_campaign_id": cid}).json()
    assert invoice["launch_lines"][0]["description"] == "Meme designers: approved designs"
    assert invoice["total_paise"] == 62_500


def test_a_campaign_with_only_designers(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    """For a brand that posts the memes on its own account."""
    admin = make_user(Role.admin)
    ops, brand = client_for(admin), _brand(db, make_user, client_for)
    shilpi = _designer(db, make_user, "meme.shilpi")
    body = launch_payload(bonus_metric="none", bonus_threshold=None, lines=_lines()[:1])
    cid = brand.post("/api/v1/launch/campaigns", json=body).json()["id"]
    campaign = f"/api/v1/launch/campaigns/{cid}"
    res = brand.post(f"{campaign}/launch", json={"accept_declarations": True})
    assert res.status_code == 200, res.text
    note = db.scalar(select(Notification).where(Notification.type == "launch_live"))
    assert note and note.body.startswith("Sunrise · 1 design · cap ₹625.")

    maker = client_for(db.get(User, shilpi.user_id))
    design = f"/api/v1/launch/bookings/{_booking(db, cid, shilpi).id}"
    assert maker.post(f"{design}/accept").status_code == 200
    png = [("files", ("m.png", PNG_BYTES, "image/png"))]
    maker.post(f"{design}/submissions", data={"confirm_rights": "true"}, files=png)
    assert brand.post(f"{design}/review", json={"decision": "approve"}).status_code == 200
    assert brand.post(f"{campaign}/complete").json()["status"] == "completed"

    report = brand.get(f"{campaign}/report")
    assert report.status_code == 200, report.text
    assert (report.json()["pages_booked"], report.json()["pages"]) == (0, [])
    assert [(d["used_by"], d["cost_paise"]) for d in report.json()["designs"]] == [(0, 62_500)]
    invoice = ops.post("/api/v1/admin/invoices", json={"launch_campaign_id": cid}).json()
    assert invoice["total_paise"] == 62_500
    assert [line["amount_paise"] for line in invoice["launch_lines"]] == [50_000, 12_500]


def test_planning_and_matching_designers(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    brand = _brand(db, make_user, client_for)
    new, busy = _designer(db, make_user, "new.one", 3), _designer(db, make_user, "big.book", 6)
    unchecked = _designer(db, make_user, "unchecked")
    unchecked.verification_status = VerificationStatus.pending
    db.commit()
    url = "/api/v1/launch/campaigns"

    # Designers earn no bonus, and need time before posting starts.
    body = launch_payload(lines=_lines(design_bonus=10_000))
    assert brand.post(url, json=body).status_code == 422
    body = launch_payload(lines=_lines(designs=2))
    soon = clock.now() + timedelta(hours=6)
    body["waves"][0]["publish_from"] = soon.isoformat()
    cid = brand.post(url, json=body).json()["id"]
    res = brand.post(f"{url}/{cid}/launch", json={"accept_declarations": True})
    assert (res.status_code, res.json()["error"]["code"]) == (409, "too_late_for_designs")

    # Ranked by record, price and portfolio; only checked designers appear.
    campaign = brand.get(f"{url}/{cid}").json()
    line = next(ln for ln in campaign["lines"] if ln["account_type"] == "designer")
    matches = brand.get(f"{url}/{cid}/lines/{line['id']}/matches").json()
    assert [m["handle"] for m in matches] == ["big.book", "new.one"]
    assert matches[0]["breakdown"]["portfolio"] == 20 and len(matches[0]["portfolio"]) == 6
    assert "usually charges ₹500 per design" in matches[0]["explanation"]
    assert new.id != busy.id

    # The recommended mix can include designs, within the same budget.
    ask = {"budget_paise": 5_000_000, "industry": "movie", "include_designers": True}
    mix = brand.post("/api/v1/launch/recommend", json=ask).json()
    assert mix["lines"][0]["account_type"] == "designer" and mix["plan"]["designs"] == 5
    assert mix["plan"]["total_paise"] <= 5_000_000 and mix["plan"]["pages"] > 0
    assert any("verified meme designers match" in note for note in mix["notes"])
    del ask["include_designers"]
    assert brand.post("/api/v1/launch/recommend", json=ask).json()["plan"]["designs"] == 0


def test_designers_stay_out_of_local_promotions(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    owner = make_user(Role.business_owner)
    _, branch = make_business(db, owner)
    client = client_for(owner)
    shilpi = _designer(db, make_user, "meme.shilpi")
    cid = client.post(
        "/api/v1/campaigns", json=campaign_payload(db, [branch.id], launch=True)
    ).json()["id"]
    assert client.get(f"/api/v1/campaigns/{cid}/matches").json() == []
    res = client.post(f"/api/v1/campaigns/{cid}/deals", json={"influencer_id": str(shilpi.id)})
    assert (res.status_code, res.json()["error"]["code"]) == (422, "is_designer")

    # Becoming a designer means finishing shop deals first, then being checked on a portfolio.
    page = make_page(db, make_user(Role.influencer), "page0")
    deal = client.post(f"/api/v1/campaigns/{cid}/deals", json={"influencer_id": str(page.id)})
    assert deal.status_code == 201, deal.text
    me = client_for(db.get(User, page.user_id))
    res = me.patch(ME, json={"account_type": "designer"})
    assert (res.status_code, res.json()["error"]["code"]) == (409, "open_deals")
    assert me.post(f"/api/v1/deals/{deal.json()['id']}/decline", json={}).status_code == 200
    profile = me.patch(ME, json={"account_type": "designer"}).json()
    assert (profile["verification_status"], profile["submitted_at"]) == ("pending", None)
    assert _upload(me, 3).json()["submitted_at"]
