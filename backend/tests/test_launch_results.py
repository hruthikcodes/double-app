"""Launch Campaign results (brief §7④), the Double team's queue, page earnings, the hourly job."""

from datetime import timedelta

from fastapi import FastAPI
from sqlalchemy.orm import Session

from app.jobs.verify import run_verification
from app.models.enums import Role
from tests.conftest import ClientFor, MakeUser
from tests.factories import PNG_BYTES
from tests.test_launch_bookings import DAY, _advance, _booking, _setup, _visit


def test_dashboard_queue_and_earnings(
    app: FastAPI, db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    s = _setup(db, make_user, client_for, pages=2, pages_needed=2, bonus_threshold=2)
    brand, ops = s["brand"], s["ops"]
    cid = s["cid"]

    # Before anything is posted the brand's whole committed budget is still free.
    report = brand.get(f"/api/v1/launch/campaigns/{cid}/report").json()
    assert report["pages_booked"] == 0 and report["remaining_budget_paise"] == 5_000_000
    assert "unique people" in report["overlap_note"]
    assert report["result_label"] == "valid ticket-link clicks"

    # Both pages accept and get their drafts approved, then post once the window opens.
    ids = [str(_booking(db, cid, p).id) for p in s["profiles"]]
    for page, bid in zip(s["pages"], ids, strict=True):
        assert page.post(f"/api/v1/launch/bookings/{bid}/accept").status_code == 200
        res = page.post(
            f"/api/v1/launch/bookings/{bid}/submissions",
            data={"caption": "#ad Weekend plans"},
            files=[("files", ("m.png", PNG_BYTES, "image/png"))],
        )
        assert res.status_code == 200, res.text
        brand.post(f"/api/v1/launch/bookings/{bid}/review", json={"decision": "approve"})
    _advance(s, 2 * DAY)
    for page, bid in zip(s["pages"], ids, strict=True):
        res = page.post(
            f"/api/v1/launch/bookings/{bid}/publish",
            json={"post_url": f"https://www.instagram.com/reel/{bid[:8]}/"},
        )
        assert res.status_code == 200, res.text
    b0, b1 = ids

    queue = ops.get("/api/v1/admin/launch/queue").json()
    assert {q["handle"] for q in queue["posts_to_verify"]} == {"page0", "page1"}
    assert queue["funding"][0]["funded_paise"] == 0  # the brand hasn't paid yet
    assert client_for(s["owner"]).get("/api/v1/admin/launch/queue").status_code == 403

    link0 = ops.post(f"/api/v1/launch/bookings/{b0}/verify").json()["tracking_url"]
    ops.post(f"/api/v1/launch/bookings/{b1}/verify")
    for visitor in ("a", "b", "c"):
        _visit(app, link0, visitor=visitor)
    s["pages"][0].post(
        f"/api/v1/launch/bookings/{b0}/metrics",
        data={"views": "52000", "reach": "40000", "shares": "900"},
        files={"file": ("i.png", PNG_BYTES, "image/png")},
    )
    queue = ops.get("/api/v1/admin/launch/queue").json()
    assert queue["posts_to_verify"] == []
    due = {(q["handle"], q["kind"]): q for q in queue["payouts_due"]}
    assert set(due) == {("page0", "base"), ("page1", "base")}
    assert due[("page0", "base")]["amount_paise"] == 350_000 and due[("page0", "base")]["due_at"]
    assert [q["handle"] for q in queue["metrics_to_confirm"]] == ["page0"]

    # The bonus window closes: page 0 (3 clicks) earns its bonus, page 1 (0) doesn't.
    _advance(s, DAY + timedelta(minutes=1))
    result = run_verification(db)
    db.commit()
    assert result is not None and result.launch_bonuses_decided == 2

    report = brand.get(f"/api/v1/launch/campaigns/{cid}/report").json()
    assert (report["pages_booked"], report["posts_published"], report["posts_pending"]) == (2, 2, 0)
    assert (report["valid_clicks"], report["results"], report["views"]) == (3, 3, 52_000)
    assert report["pages_reporting"] == 1
    # Earned: ₹3,500 + ₹500 (page 0) + ₹3,500 (page 1) = ₹7,500; + 20% fee = ₹9,375.
    assert report["spend"]["earned_total_paise"] == 937_500
    assert report["cost_per_result_paise"] == 312_500  # ₹9,375 / 3 clicks
    assert report["cost_per_thousand_views_paise"] == 18_029  # ₹9,375 per 52K views
    best = report["best_pages"]
    assert best[0]["page"]["handle"] == "page0" and best[0]["cost_per_result_paise"] == 166_667
    assert {w["name"]: w["valid_clicks"] for w in report["waves"]} == {"Opening weekend": 3}
    assert sum(d["valid_clicks"] for d in report["daily"]) == 3
    # The cap left for more pages: budget minus what's committed (incl. fee) = ₹50,000 - ₹9,375.
    assert report["remaining_budget_paise"] == 5_000_000 - 937_500

    queue = ops.get("/api/v1/admin/launch/queue").json()
    kinds = {(q["handle"], q["kind"]) for q in queue["payouts_due"]}
    assert kinds == {("page0", "base"), ("page0", "bonus"), ("page1", "base")}

    # Page earnings.
    ops.post(
        f"/api/v1/launch/bookings/{b0}/payouts",
        json={"kind": "base", "amount_paise": 350_000, "reference": "UPI 77"},
    )
    earnings = s["pages"][0].get("/api/v1/launch/earnings").json()
    assert (earnings["earned_paise"], earnings["paid_paise"], earnings["owed_paise"]) == (
        400_000,
        350_000,
        50_000,
    )
    assert earnings["delivered_posts"] == 1 and earnings["rows"][0]["campaign_title"]
    assert client_for(s["owner"]).get("/api/v1/launch/earnings").status_code == 403

    # Admin overview and the page's public record.
    overview = ops.get("/api/v1/admin/overview").json()
    assert overview["active_launch_campaigns"] == 1 and overview["launch_actions"] >= 3
    public = client_for(None).get("/api/v1/public/influencers/page0").json()
    assert public["record"]["launch_posts_delivered"] == 1

    # Strangers can't read results.
    other = client_for(make_user(Role.business_owner))
    assert other.get(f"/api/v1/launch/campaigns/{cid}/report").status_code == 403


def test_hourly_job_expires_offers(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    s = _setup(db, make_user, client_for)
    _advance(s, timedelta(hours=25))
    result = run_verification(db)
    db.commit()
    assert result is not None and result.launch_offers_expired == 1
    assert _booking(db, s["cid"], s["profiles"][1]).status.value == "offered"
    res = s["ops"].post("/api/v1/admin/jobs/verify")
    assert res.status_code == 200 and res.json()["launch_offers_expired"] == 0
