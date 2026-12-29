from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, Notification
from app.models.enums import Role
from tests.conftest import ClientFor, MakeUser
from tests.factories import make_influencer, make_redemption
from tests.scenario import offer_world


def test_platform_settings(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    admin = client_for(make_user(Role.admin))
    settings = {s["key"]: s for s in admin.get("/api/v1/admin/settings").json()}
    assert settings["fee_per_bill_paise"]["value"] == 3000
    assert settings["fee_cap_paise"]["value"] == 150000
    r = admin.patch("/api/v1/admin/settings", json={"values": {"fee_per_bill_paise": 2500}})
    assert r.status_code == 200, r.text
    assert {s["key"]: s["value"] for s in r.json()}["fee_per_bill_paise"] == 2500
    assert admin.patch("/api/v1/admin/settings", json={"values": {"nope": 1}}).status_code == 400
    r = admin.patch("/api/v1/admin/settings", json={"values": {"default_code_expiry_hours": 0}})
    assert r.status_code == 422
    assert db.scalar(select(AuditLog.action).where(AuditLog.action == "settings.updated"))
    owner = client_for(make_user(Role.business_owner))
    assert owner.get("/api/v1/admin/settings").status_code == 403


def test_leads(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    admin_user = make_user(Role.admin)
    public = client_for(None)
    r = public.post(
        "/api/v1/leads",
        json={
            "name": "Priya",
            "email": "priya@bakery.in",
            "business_name": "Priya's Bakes",
            "city": "Hyderabad",
            "message": "Please run a campaign for our new KPHB outlet.",
        },
    )
    assert r.status_code == 201, r.text
    assert public.post("/api/v1/leads", json={"name": "x", "email": "bad"}).status_code == 422
    note = db.scalar(select(Notification).where(Notification.user_id == admin_user.id))
    assert note is not None and note.type == "lead_received" and note.link == "/admin/leads"

    admin = client_for(admin_user)
    leads = admin.get("/api/v1/admin/leads", params={"status": "new"}).json()
    assert leads["total"] == 1
    for words, found in {"priya's bak": 1, "@bakery.in": 1, "PRIYA": 1, "%": 0, "_": 0}.items():
        search = admin.get("/api/v1/admin/leads", params={"q": words}).json()
        assert (words, search["total"]) == (words, found)
    lead_id = leads["items"][0]["id"]
    r = admin.patch(
        f"/api/v1/admin/leads/{lead_id}", json={"status": "contacted", "notes": "Called"}
    )
    assert (r.json()["status"], r.json()["notes"]) == ("contacted", "Called")
    assert client_for(make_user(Role.business_owner)).get("/api/v1/admin/leads").status_code == 403


def test_public_influencer_profile(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    from app.models.enums import CampaignStatus, RedemptionStatus

    w = offer_world(db, make_user)
    make_redemption(db, w.deal, w.branch, w.staff, status=RedemptionStatus.verified)
    make_redemption(db, w.deal, w.branch, w.staff, status=RedemptionStatus.refunded)
    w.campaign.status = CampaignStatus.completed
    db.commit()

    r = client_for(None).get("/api/v1/public/influencers/@FoodieRaj")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["verified"] is True
    assert body["record"] == {
        "campaigns_completed": 1,
        "verified_bills": 1,
        "areas_reached": ["Chandanagar"],
        "businesses_worked_with": 1,
        "launch_posts_delivered": 0,
    }
    assert "paise" not in r.text and "commission" not in r.text  # no earnings in public

    pending_user = make_user(Role.influencer)
    make_influencer(db, pending_user, "newcomer", verified=False)
    assert client_for(None).get("/api/v1/public/influencers/newcomer").status_code == 404
    assert client_for(pending_user).get("/api/v1/public/influencers/newcomer").status_code == 200
    assert client_for(None).get("/api/v1/public/influencers/ghost").status_code == 404


def test_a_disabled_creators_page_is_hidden(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    raj = make_user(Role.influencer)
    make_influencer(db, raj, "foodieraj")
    url = "/api/v1/public/influencers/foodieraj"
    assert client_for(None).get(url).status_code == 200
    raj.is_active = False
    db.commit()
    assert client_for(None).get(url).status_code == 404
    assert client_for(make_user(Role.admin)).get(url).status_code == 200


def test_public_pricing(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    public = client_for(None)
    assert public.get("/api/v1/public/pricing").json() == {
        "fee_per_bill_paise": 3000,
        "fee_cap_paise": 150000,
    }
    admin = client_for(make_user(Role.admin))
    admin.patch("/api/v1/admin/settings", json={"values": {"fee_cap_paise": 200000}})
    assert public.get("/api/v1/public/pricing").json()["fee_cap_paise"] == 200000
