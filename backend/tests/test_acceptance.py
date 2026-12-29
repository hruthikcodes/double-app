"""BRIEF §12 — the end-to-end acceptance test, through the public API.

Café Mocha in Chandanagar runs "Free coffee with lunch"; @foodieraj counters at 12%; a customer
gets a code; staff link it to bill B-1001 for ₹600; the job verifies it; the owner pays the
influencer; an admin invoices NextBanyan's fee.
"""

from datetime import timedelta

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core import clock
from app.jobs.verify import run_verification
from app.models.enums import Role
from tests.conftest import MakeUser
from tests.factories import (
    campaign_payload,
    locality,
    make_business,
    make_campaign,
    make_deal,
    make_influencer,
    make_redemption,
)

PASSWORD = "correct-horse-42"


def seed_influencers(db: Session, make_user: MakeUser) -> None:
    """Five verified Hyderabad food/lifestyle influencers; @foodieraj has the most Chandanagar."""
    people = [
        ("foodieraj", ("food",), {"Chandanagar": 2200, "Miyapur": 900, "Lingampally": 700}),
        ("hyderabadi_bites", ("food",), {"Chandanagar": 1100, "Kukatpally": 2400, "KPHB": 900}),
        ("miyapur_munchies", ("food", "family"), {"Miyapur": 1800, "Chandanagar": 600}),
        ("gachibowli_grams", ("lifestyle", "food"), {"Gachibowli": 2500, "Madhapur": 1800}),
        ("styleby_sana", ("lifestyle", "fashion"), {"Banjara Hills": 2000, "Chandanagar": 1500}),
    ]
    for handle, niches, areas in people:
        make_influencer(
            db,
            make_user(Role.influencer, email=f"{handle}@example.com", password=PASSWORD),
            handle,
            niches=niches,
            cities={"Hyderabad": 7000},
            localities=areas,
            ages={"18-24": 4200, "25-34": 3300, "35-44": 1500},
        )


def login(client: TestClient, email: str) -> TestClient:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return client


def refresh(client: TestClient) -> TestClient:
    """After the clock jumps days ahead, the 15-minute access token is renewed via refresh."""
    assert client.post("/api/v1/auth/refresh").status_code == 200
    return client


def test_reel_to_receipt(db: Session, make_user: MakeUser, app: FastAPI) -> None:
    seed_influencers(db, make_user)
    make_user(Role.admin, email="admin@example.com", password=PASSWORD)

    # 1. A business signs up and creates Café Mocha with a branch in Chandanagar, Hyderabad.
    owner = TestClient(app)
    r = owner.post(
        "/api/v1/auth/signup",
        json={
            "email": "owner@cafemocha.in",
            "password": PASSWORD,
            "full_name": "Meera Rao",
            "role": "business_owner",
        },
    )
    assert r.status_code == 201, r.text
    r = owner.post("/api/v1/businesses", json={"name": "Café Mocha", "category": "cafe"})
    assert r.status_code == 201, r.text
    business_id = r.json()["id"]
    r = owner.post(
        f"/api/v1/businesses/{business_id}/branches",
        json={
            "name": "Café Mocha Chandanagar",
            "address": "Plot 12, Main Road, Chandanagar",
            "locality_id": str(locality(db, "Chandanagar").id),
        },
    )
    assert r.status_code == 201, r.text
    branch_id = r.json()["id"]

    # 2. Campaign: free coffee with lunch, Chandanagar + Miyapur, 18–34, food, 10%, ₹5,000.
    r = owner.post(
        "/api/v1/campaigns",
        json=campaign_payload(db, [branch_id], budget_paise=500000, launch=True),
    )
    assert r.status_code == 201, r.text
    campaign = r.json()
    assert campaign["status"] == "active" and campaign["can_issue_codes"]

    # 3. Find influencers: the food creator with the most Chandanagar followers comes first.
    matches = owner.get(f"/api/v1/campaigns/{campaign['id']}/matches").json()
    top = matches[0]
    assert top["handle"] == "foodieraj"
    assert top["explanation"].startswith("22% of followers in Chandanagar")
    assert "aged 18–34" in top["explanation"]

    # 4. Propose; the influencer counters at 12%; the business accepts the counter.
    r = owner.post(
        f"/api/v1/campaigns/{campaign['id']}/deals",
        json={"influencer_id": top["influencer_id"], "message": "Lunch crowd loves you!"},
    )
    assert r.status_code == 201, r.text
    deal_id = r.json()["id"]
    influencer = login(TestClient(app), "foodieraj@example.com")
    r = influencer.post(f"/api/v1/deals/{deal_id}/counter", json={"commission_bps": 1200})
    assert r.json()["status"] == "countered"
    r = owner.post(f"/api/v1/deals/{deal_id}/accept", json={})
    deal = r.json()
    assert deal["status"] == "accepted"
    assert deal["slug"] == "cafe-mocha-x-foodieraj"
    assert deal["offer_url"].endswith("/o/cafe-mocha-x-foodieraj")

    # 5. A customer opens the offer link and gets a code; a refresh shows the same code.
    customer = TestClient(app)
    page = customer.get(f"/api/v1/offers/{deal['slug']}").json()
    assert page["available"] and page["influencer"]["handle"] == "foodieraj"
    code = customer.post(f"/api/v1/offers/{deal['slug']}/codes", json={}).json()["code"]
    assert code.startswith("NXB-") and len(code) == 10
    # The page stores the code in localStorage and re-checks it on refresh:
    again = customer.get(f"/api/v1/offers/{deal['slug']}/codes/{code}").json()
    assert (again["code"], again["status"]) == (code, "issued")

    # 6. Staff redeem it with bill B-1001 for ₹600 → pending, ₹72 commission, ₹30 fee.
    r = owner.post(
        f"/api/v1/businesses/{business_id}/staff",
        json={
            "email": "sam@cafemocha.in",
            "full_name": "Sam Cashier",
            "password": PASSWORD,
            "branch_ids": [branch_id],
        },
    )
    assert r.status_code == 201, r.text
    staff = login(TestClient(app), "sam@cafemocha.in")
    clock.advance(timedelta(minutes=5))  # a real customer takes a while to reach the till
    staff = refresh(staff)

    def redeem(c: str, bill: str, amount: int = 60000) -> httpx.Response:
        return staff.post(
            "/api/v1/redeem",
            json={
                "branch_id": branch_id,
                "code": c,
                "bill_number": bill,
                "bill_amount_paise": amount,
            },
        )

    r = redeem(code, "B-1001")
    assert r.status_code == 201, r.text
    first = r.json()
    assert first["status"] == "pending" and first["flag_reasons"] == []
    assert (first["commission_paise"], first["double_fee_paise"]) == (7200, 3000)

    # 7. The same code again → rejected. B-1001 again with a new code → rejected.
    assert redeem(code, "B-1002").json()["error"]["code"] == "code_used"
    second_code = customer.post(f"/api/v1/offers/{deal['slug']}/codes", json={}).json()["code"]
    clock.advance(timedelta(minutes=2))
    staff = refresh(staff)
    assert redeem(second_code, "B-1001").json()["error"]["code"] == "duplicate_bill"

    # 8. Another redemption is refunded within the window → excluded from all totals.
    r = redeem(second_code, "B-1002", 80000)
    assert r.status_code == 201, r.text
    refund = staff.post(f"/api/v1/redemptions/{r.json()['id']}/refund", json={"note": "Returned"})
    assert refund.json()["status"] == "refunded"

    # 9. After the verification job (clock moved forward) the first bill is verified and shows
    #    up in both dashboards with the right cost per bill.
    clock.advance(timedelta(days=3, hours=1))
    result = run_verification(db)
    db.commit()
    assert result is not None and result.verified == 1
    owner, influencer, staff = refresh(owner), refresh(influencer), refresh(staff)

    report = owner.get("/api/v1/reports/business").json()
    totals = report["totals"]
    assert totals["verified_bills"] == 1
    assert totals["codes_issued"] == 2
    assert totals["refunded"] == 1
    assert totals["sales_paise"] == 60000
    assert totals["commission_paise"] == 7200
    assert totals["double_fee_paise"] == 3000
    assert totals["cost_per_bill_paise"] == 10200  # (₹72 + ₹30) / 1 bill
    assert totals["conversion_bps"] == 5000  # 1 verified bill / 2 codes
    [row] = report["influencers"]
    assert row["handle"] == "foodieraj" and row["metrics"]["cost_per_bill_paise"] == 10200

    mine = influencer.get("/api/v1/reports/influencer").json()
    assert mine["totals"]["verified_bills"] == 1
    assert mine["earned_paise"] == 7200 and mine["outstanding_paise"] == 7200
    assert mine["businesses"][0]["business_name"] == "Café Mocha"

    # 10. Fee cap: 40 bills → ₹1,200; 60 bills → ₹1,500 (on fresh campaigns).
    db_owner = make_user(Role.business_owner)
    cap_business, cap_branch = make_business(db, db_owner, name="Cap Cafe", branch_area="KPHB")
    cap_influencer = make_influencer(db, make_user(Role.influencer), "capcheck")
    for bills, expected in ((40, 120000), (60, 150000)):
        c = make_campaign(db, cap_business, [cap_branch], db_owner, title=f"{bills} bills")
        d = make_deal(db, c, cap_influencer, commission_bps=1000, slug=f"cap-{bills}")
        start = clock.now() - timedelta(days=5)
        for i in range(bills):
            make_redemption(db, d, cap_branch, db_owner, created_at=start + timedelta(seconds=i))
        assert run_verification(db) is not None
        db.commit()
        cap_report = TestClient(app)
        admin_client = login(cap_report, "admin@example.com")
        r = admin_client.get(
            "/api/v1/reports/business",
            params={"business_id": str(cap_business.id), "campaign_id": str(c.id)},
        )
        assert r.json()["totals"]["double_fee_paise"] == expected

    # 11. The owner records the payment; the influencer confirms; the balance is ₹0.
    period = clock.period_of(clock.now())
    r = owner.post(
        "/api/v1/payouts",
        json={
            "influencer_id": top["influencer_id"],
            "period": period,
            "amount_paise": 7200,
            "reference": "UPI 4321 0987 6543",
        },
    )
    assert r.status_code == 201, r.text
    payout_id = r.json()["id"]
    r = influencer.post(f"/api/v1/payouts/{payout_id}/confirm")
    assert r.status_code == 200 and r.json()["influencer_confirmed_at"] is not None
    balances = owner.get("/api/v1/settlements/balances").json()
    assert [(b["handle"], b["outstanding_paise"]) for b in balances] == [("foodieraj", 0)]
    assert influencer.get("/api/v1/reports/influencer").json()["outstanding_paise"] == 0
    statement = owner.get("/api/v1/settlements/statement", params={"period": period}).json()
    assert statement["commission_paise"] == 7200 and statement["paid_for_period_paise"] == 7200

    # 12. An admin generates the monthly invoice with the right NextBanyan fee and marks it paid.
    admin_client = login(TestClient(app), "admin@example.com")
    r = admin_client.post(
        "/api/v1/admin/invoices", json={"business_id": business_id, "period": period}
    )
    assert r.status_code == 201, r.text
    invoice = r.json()
    assert invoice["subtotal_paise"] == 3000 and invoice["total_paise"] == 3000
    assert invoice["status"] == "draft"
    r = admin_client.post(f"/api/v1/admin/invoices/{invoice['id']}/issue")
    assert r.json()["status"] == "issued"
    assert r.json()["number"] == f"NXB-{clock.to_ist(clock.now()).year}-0001"
    r = admin_client.post(f"/api/v1/admin/invoices/{invoice['id']}/mark-paid")
    assert r.json()["status"] == "paid"
    assert owner.get(f"/api/v1/invoices/{invoice['id']}").json()["status"] == "paid"

    # 13. Staff can't open the owner's reports; an influencer can't see another's deals.
    assert staff.get("/api/v1/reports/business").status_code == 403
    other = login(TestClient(app), "hyderabadi_bites@example.com")
    assert other.get(f"/api/v1/deals/{deal_id}").status_code == 403
    assert other.get("/api/v1/deals").json()["total"] == 0
