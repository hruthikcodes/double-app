from datetime import timedelta

from sqlalchemy.orm import Session

from app.core import clock
from app.models.enums import CodeStatus, RedemptionStatus, Role
from tests.conftest import ClientFor, MakeUser
from tests.factories import make_code, make_deal, make_influencer, make_redemption
from tests.scenario import offer_world

V = RedemptionStatus.verified


def test_business_report_metrics(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    w = offer_world(db, make_user, commission_bps=1000)
    # @foodieraj: 4 codes → 3 verified ₹600 bills (₹60 + ₹30 each), 1 refunded.
    for _ in range(4):
        make_code(db, w.deal)
    for _ in range(3):
        make_redemption(db, w.deal, w.branch, w.staff, status=V, double_fee_paise=3000)
    make_redemption(db, w.deal, w.branch, w.staff, status=RedemptionStatus.refunded)
    make_redemption(db, w.deal, w.branch, w.staff, status=RedemptionStatus.pending)
    # @cheapbites: 3 verified ₹300 bills at 10% (₹30 + ₹30 each) → cheaper per bill.
    cheap = make_influencer(db, make_user(Role.influencer), "cheapbites")
    cheap_deal = make_deal(db, w.campaign, cheap, commission_bps=1000, slug="cheap")
    for _ in range(3):
        make_redemption(
            db, cheap_deal, w.branch, w.staff, status=V, bill_paise=30000, double_fee_paise=3000
        )

    r = client_for(w.owner).get("/api/v1/reports/business")
    assert r.status_code == 200, r.text
    report = r.json()
    t = report["totals"]
    # make_redemption also issues one code per bill.
    assert t["codes_issued"] == 4 + 5 + 3
    assert (t["verified_bills"], t["refunded"], t["pending"]) == (6, 1, 1)
    assert t["sales_paise"] == 3 * 60000 + 3 * 30000
    assert t["commission_paise"] == 3 * 6000 + 3 * 3000
    assert t["double_fee_paise"] == 6 * 3000
    assert t["cost_per_bill_paise"] == (27000 + 18000) // 6
    assert report["active_campaigns"] == 1
    assert report["campaigns"][0]["metrics"]["verified_bills"] == 6

    rows = {row["handle"]: row for row in report["influencers"]}
    assert rows["foodieraj"]["metrics"]["cost_per_bill_paise"] == 9000
    assert rows["foodieraj"]["metrics"]["conversion_bps"] == round(3 / 9 * 10000)
    assert rows["cheapbites"]["metrics"]["cost_per_bill_paise"] == 6000
    assert rows["cheapbites"]["worth_booking_again"] is True
    assert rows["foodieraj"]["worth_booking_again"] is False

    daily = report["daily"]
    assert len(daily) == 30
    assert daily[-1]["date"] == clock.to_ist(clock.now()).date().isoformat()
    assert daily[-1]["verified_bills"] == 6
    assert sum(d["verified_bills"] for d in daily) == 6

    # Filter to one campaign; access rules.
    r = client_for(w.owner).get(
        "/api/v1/reports/business", params={"campaign_id": str(w.campaign.id)}
    )
    assert r.json()["campaign_id"] == str(w.campaign.id)
    assert client_for(w.staff).get("/api/v1/reports/business").status_code == 403
    assert client_for(w.influencer_user).get("/api/v1/reports/business").status_code == 403
    rival = make_user(Role.business_owner)
    assert client_for(rival).get("/api/v1/reports/business").status_code == 404  # no business
    r = client_for(rival).get(
        "/api/v1/reports/business", params={"campaign_id": str(w.campaign.id)}
    )
    assert r.status_code == 403
    admin = client_for(make_user(Role.admin))
    assert admin.get("/api/v1/reports/business").status_code == 422
    r = admin.get("/api/v1/reports/business", params={"business_id": str(w.business.id)})
    assert r.json()["totals"]["verified_bills"] == 6


def test_csv_export(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    w = offer_world(db, make_user)
    make_redemption(
        db, w.deal, w.branch, w.staff, status=V, bill_number="B-1", double_fee_paise=3000
    )
    make_redemption(
        db, w.deal, w.branch, w.staff, status=RedemptionStatus.refunded, bill_number="B-2"
    )
    r = client_for(w.owner).get("/api/v1/reports/business/redemptions.csv")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    disposition = r.headers["content-disposition"]
    assert disposition.startswith('attachment; filename="nextbanyan-cafe-mocha-')
    text = r.content.decode("utf-8-sig")
    lines = text.strip().splitlines()
    assert lines[0].startswith("Date (IST),Time (IST),Campaign,Influencer")
    assert len(lines) == 3
    assert "B-1" in lines[1] and "600.00,72.00,30.00,verified" in lines[1]
    assert "B-2" in lines[2] and "0.00,0.00,refunded" in lines[2]
    only_verified = client_for(w.owner).get(
        "/api/v1/reports/business/redemptions.csv", params={"status": "verified"}
    )
    assert len(only_verified.content.decode("utf-8-sig").strip().splitlines()) == 2
    assert client_for(w.staff).get("/api/v1/reports/business/redemptions.csv").status_code == 403


def test_csv_export_neutralises_formulas(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    w = offer_world(db, make_user)
    make_redemption(db, w.deal, w.branch, w.staff, status=V, bill_number="=HYPERLINK(1)")
    r = client_for(w.owner).get("/api/v1/reports/business/redemptions.csv")
    row = r.content.decode("utf-8-sig").strip().splitlines()[1]
    assert "'=HYPERLINK(1)" in row
    assert ",=HYPERLINK" not in row


def test_influencer_report(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    w = offer_world(db, make_user)
    make_code(db, w.deal, status=CodeStatus.expired)
    make_redemption(db, w.deal, w.branch, w.staff, status=V)
    make_redemption(db, w.deal, w.branch, w.staff, status=RedemptionStatus.pending)
    r = client_for(w.influencer_user).get("/api/v1/reports/influencer")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["deals_by_status"] == {"accepted": 1}
    assert body["deals"][0]["offer_url"].endswith("/o/cafe-mocha-x-foodieraj")
    assert body["totals"]["verified_bills"] == 1 and body["totals"]["pending"] == 1
    assert body["earned_paise"] == 7200 and body["outstanding_paise"] == 7200
    assert body["businesses"][0]["business_name"] == "Café Mocha"
    assert client_for(w.owner).get("/api/v1/reports/influencer").status_code == 403


def test_admin_overview(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    w = offer_world(db, make_user)
    make_redemption(db, w.deal, w.branch, w.staff, status=V, double_fee_paise=3000)
    make_redemption(
        db,
        w.deal,
        w.branch,
        w.staff,
        status=RedemptionStatus.flagged,
        created_at=clock.now() - timedelta(minutes=1),
    )
    r = client_for(make_user(Role.admin)).get("/api/v1/admin/overview")
    assert r.status_code == 200, r.text
    o = r.json()
    assert (o["businesses"], o["influencers"], o["verified_influencers"]) == (1, 1, 1)
    assert (o["active_campaigns"], o["verified_bills"], o["gmv_paise"]) == (1, 1, 60000)
    assert o["double_revenue_month_paise"] == 3000
    assert o["flagged_redemptions"] == 1
    assert o["month"] == clock.period_of(clock.now())
    assert client_for(w.owner).get("/api/v1/admin/overview").status_code == 403
