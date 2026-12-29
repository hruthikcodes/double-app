from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.models import Notification, Redemption
from app.models.enums import PricingPlan, RedemptionStatus, Role
from app.services import platform_settings
from tests.conftest import ClientFor, MakeUser
from tests.factories import make_redemption
from tests.scenario import offer_world

V = RedemptionStatus.verified


def test_invoice_lifecycle(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    admin_user = make_user(Role.admin)
    admin = client_for(admin_user)
    w = offer_world(db, make_user)
    for _ in range(3):
        make_redemption(db, w.deal, w.branch, w.staff, status=V, double_fee_paise=3000)
    make_redemption(
        db, w.deal, w.branch, w.staff, status=RedemptionStatus.pending, double_fee_paise=3000
    )
    period = clock.period_of(clock.now())
    body = {"business_id": str(w.business.id), "period": period}

    r = admin.post("/api/v1/admin/invoices", json=body)
    assert r.status_code == 201, r.text
    inv = r.json()
    assert inv["status"] == "draft" and inv["number"].startswith("DRAFT-")
    assert inv["subtotal_paise"] == 9000 and inv["tax_paise"] == 0 and inv["total_paise"] == 9000
    [line] = inv["line_items"]
    assert (line["verified_bills"], line["amount_paise"], line["capped"]) == (3, 9000, False)
    assert "accountant" in inv["tax_note"]
    linked = db.scalars(select(Redemption).where(Redemption.invoice_id.is_not(None))).all()
    assert len(linked) == 3

    # The same bills can't be invoiced twice.
    r = admin.post("/api/v1/admin/invoices", json=body)
    assert (r.status_code, r.json()["error"]["code"]) == (422, "nothing_to_invoice")

    # Owners don't see drafts.
    owner = client_for(w.owner)
    assert owner.get(f"/api/v1/invoices/{inv['id']}").status_code == 403
    assert owner.get("/api/v1/invoices").json()["total"] == 0

    r = admin.post(f"/api/v1/admin/invoices/{inv['id']}/issue")
    year = clock.to_ist(clock.now()).year
    assert (r.json()["status"], r.json()["number"]) == ("issued", f"NXB-{year}-0001")
    note = db.scalar(select(Notification).where(Notification.user_id == w.owner.id))
    assert note is not None and note.type == "invoice_issued"
    assert owner.get(f"/api/v1/invoices/{inv['id']}").json()["number"] == f"NXB-{year}-0001"
    assert admin.post(f"/api/v1/admin/invoices/{inv['id']}/issue").status_code == 409

    # Voiding releases the bills; the next invoice takes the next number.
    assert admin.post(f"/api/v1/admin/invoices/{inv['id']}/void").json()["status"] == "void"
    assert db.scalar(select(Redemption.id).where(Redemption.invoice_id.is_not(None))) is None
    r = admin.post("/api/v1/admin/invoices", json=body)
    again = r.json()
    r = admin.post(f"/api/v1/admin/invoices/{again['id']}/issue")
    assert r.json()["number"] == f"NXB-{year}-0002"
    assert admin.post(f"/api/v1/admin/invoices/{again['id']}/mark-paid").json()["status"] == "paid"
    assert admin.post(f"/api/v1/admin/invoices/{again['id']}/void").status_code == 409

    listing = admin.get("/api/v1/admin/invoices", params={"business_id": str(w.business.id)})
    assert listing.json()["total"] == 2
    for words, found in {"-0002": 1, w.business.name.upper(): 2, "nobody": 0}.items():
        search = admin.get("/api/v1/admin/invoices", params={"q": words}).json()
        assert (words, search["total"]) == (words, found)
    assert owner.get("/api/v1/invoices").json()["total"] == 2
    assert client_for(w.owner).post("/api/v1/admin/invoices", json=body).status_code == 403


def test_invoice_tax_and_scope(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    admin_user = make_user(Role.admin)
    platform_settings.update(db, {"invoice_tax_bps": 1800}, admin_user.id)
    w = offer_world(db, make_user)
    make_redemption(db, w.deal, w.branch, w.staff, status=V, double_fee_paise=3000)
    admin = client_for(admin_user)
    r = admin.post(
        "/api/v1/admin/invoices",
        json={"business_id": str(w.business.id), "campaign_id": str(w.campaign.id)},
    )
    inv = r.json()
    assert (inv["subtotal_paise"], inv["tax_bps"], inv["tax_paise"], inv["total_paise"]) == (
        3000,
        1800,
        540,
        3540,
    )
    r = admin.post("/api/v1/admin/invoices", json={"business_id": str(w.business.id)})
    assert r.status_code == 422  # needs a month or a campaign


def test_nothing_to_invoice_for_subscription(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    w = offer_world(db, make_user)
    w.branch.pricing_plan = PricingPlan.subscription
    db.commit()
    make_redemption(db, w.deal, w.branch, w.staff, status=V)
    r = client_for(make_user(Role.admin)).post(
        "/api/v1/admin/invoices",
        json={"business_id": str(w.business.id), "period": clock.period_of(clock.now())},
    )
    assert (r.status_code, r.json()["error"]["code"]) == (422, "nothing_to_invoice")
