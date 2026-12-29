from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.models import AuditLog, Campaign
from app.models.enums import BusinessStatus, DealStatus, Role
from app.services import platform_settings
from tests.conftest import ClientFor, MakeUser
from tests.factories import (
    campaign_payload,
    city,
    locality,
    make_business,
    make_campaign,
    make_deal,
    make_influencer,
)


def test_owner_creates_draft_campaign_with_fee_terms_copied(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    owner = make_user(Role.business_owner)
    _, branch = make_business(db, owner)
    c = client_for(owner)

    r = c.post("/api/v1/campaigns", json=campaign_payload(db, [branch.id]))
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "draft"
    assert body["is_managed"] is False
    assert body["business_name"] == "Café Mocha"
    assert body["double_fee_per_bill_paise"] == 3000
    assert body["double_fee_cap_paise"] == 150000
    assert body["code_expiry_hours"] == 72
    assert body["refund_window_days"] == 3
    assert [loc["name"] for loc in body["target_localities"]] == ["Chandanagar", "Miyapur"]
    assert body["branches"][0]["locality_name"] == "Chandanagar"
    assert body["can_issue_codes"] is False
    assert body["issue_block_reason"] == "not_launched"

    # Changing platform settings later never changes this campaign.
    admin = make_user(Role.admin)
    platform_settings.update(db, {"fee_per_bill_paise": 5000, "fee_cap_paise": 99900}, admin.id)
    r = c.get(f"/api/v1/campaigns/{body['id']}")
    assert r.json()["double_fee_per_bill_paise"] == 3000
    assert r.json()["double_fee_cap_paise"] == 150000
    # ...but new campaigns pick up the new values.
    r = c.post("/api/v1/campaigns", json=campaign_payload(db, [branch.id], launch=True))
    assert r.json()["double_fee_per_bill_paise"] == 5000
    assert r.json()["status"] == "active"
    assert r.json()["can_issue_codes"] is True

    actions = db.scalars(select(AuditLog.action).where(AuditLog.entity_type == "campaign")).all()
    assert actions.count("campaign.created") == 2


def test_campaign_validation(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    owner = make_user(Role.business_owner)
    _, branch = make_business(db, owner)
    other_owner = make_user(Role.business_owner)
    _, other_branch = make_business(db, other_owner, name="Other Cafe", branch_area="Miyapur")
    c = client_for(owner)
    now = clock.now()

    bad_dates = campaign_payload(
        db, [branch.id], starts_at=now.isoformat(), ends_at=(now - timedelta(days=1)).isoformat()
    )
    r = c.post("/api/v1/campaigns", json=bad_dates)
    assert r.status_code == 422
    assert "end date" in r.json()["error"]["details"][0]["msg"]

    r = c.post("/api/v1/campaigns", json=campaign_payload(db, [other_branch.id]))
    assert r.status_code == 422
    assert "branches" in r.json()["error"]["message"]

    wrong_city = campaign_payload(db, [branch.id], target_city_id=str(city(db, "Pune").id))
    r = c.post("/api/v1/campaigns", json=wrong_city)
    assert r.status_code == 422
    assert "target city" in r.json()["error"]["message"]

    r = c.post("/api/v1/campaigns", json=campaign_payload(db, []))
    assert r.status_code == 422
    r = c.post(
        "/api/v1/campaigns", json=campaign_payload(db, [branch.id], default_commission_bps=0)
    )
    assert r.status_code == 422
    r = c.post(
        "/api/v1/campaigns", json=campaign_payload(db, [branch.id], target_age_brackets=["99+"])
    )
    assert r.status_code == 422


def test_campaign_access_rules(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    owner = make_user(Role.business_owner)
    business, branch = make_business(db, owner)
    campaign = make_campaign(db, business, [branch], owner)
    url = f"/api/v1/campaigns/{campaign.id}"

    other_owner = make_user(Role.business_owner)
    rival, rival_branch = make_business(db, other_owner, name="Rival Cafe")
    assert client_for(other_owner).get(url).status_code == 403
    assert client_for(make_user(Role.influencer)).get(url).status_code == 403
    assert client_for(make_user(Role.business_staff)).get(url).status_code == 403
    assert client_for(None).get(url).status_code == 401
    assert client_for(make_user(Role.admin)).get(url).status_code == 200
    assert client_for(owner).get(url).status_code == 200
    assert client_for(owner).get(f"{url}/matches").status_code == 200
    assert client_for(other_owner).get(f"{url}/matches").status_code == 403
    assert client_for(other_owner).patch(url, json={"title": "Mine now"}).status_code == 403

    # Owners can't create campaigns for someone else's business.
    r = client_for(owner).post(
        "/api/v1/campaigns",
        json=campaign_payload(db, [branch.id], business_id=str(rival.id)),
    )
    assert r.status_code == 403

    # Lists are scoped to the owner's business.
    make_campaign(db, rival, [rival_branch], other_owner)
    r = client_for(owner).get("/api/v1/campaigns")
    assert r.json()["total"] == 1
    assert client_for(make_user(Role.influencer)).get("/api/v1/campaigns").status_code == 403


def test_admin_creates_managed_campaign(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    owner = make_user(Role.business_owner)
    business, branch = make_business(db, owner)
    admin = make_user(Role.admin)
    c = client_for(admin)

    r = c.post("/api/v1/campaigns", json=campaign_payload(db, [branch.id]))
    assert r.status_code == 422  # admins must say which business

    r = c.post(
        "/api/v1/campaigns",
        json=campaign_payload(db, [branch.id], business_id=str(business.id), launch=True),
    )
    assert r.status_code == 201, r.text
    assert r.json()["is_managed"] is True

    # The owner sees the managed campaign too.
    r = client_for(owner).get("/api/v1/campaigns")
    assert r.json()["items"][0]["is_managed"] is True
    assert c.get("/api/v1/campaigns", params={"managed": "true"}).json()["total"] == 1
    assert c.get("/api/v1/campaigns", params={"managed": "false"}).json()["total"] == 0


def test_status_transitions(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    owner = make_user(Role.business_owner)
    _, branch = make_business(db, owner)
    c = client_for(owner)
    cid = c.post("/api/v1/campaigns", json=campaign_payload(db, [branch.id])).json()["id"]

    def act(action: str) -> tuple[int, dict]:
        r = c.post(f"/api/v1/campaigns/{cid}/status", json={"action": action})
        return r.status_code, r.json()

    assert act("pause")[0] == 409
    code, body = act("launch")
    assert (code, body["status"]) == (200, "active")
    assert act("launch")[0] == 409
    code, body = act("pause")
    assert (body["status"], body["issue_block_reason"]) == ("paused", "paused")
    assert act("resume")[1]["status"] == "active"
    code, body = act("complete")
    assert (body["status"], body["issue_block_reason"]) == ("completed", "ended")
    assert act("resume")[0] == 409
    assert c.patch(f"/api/v1/campaigns/{cid}", json={"title": "x"}).status_code == 409

    logged = db.scalars(
        select(AuditLog.data)
        .where(AuditLog.action == "campaign.status_changed")
        .order_by(AuditLog.created_at)
    ).all()
    assert [d["new"] for d in logged] == ["active", "paused", "active", "completed"]


def test_cancel_closes_open_deals(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    owner = make_user(Role.business_owner)
    business, branch = make_business(db, owner)
    campaign = make_campaign(db, business, [branch], owner)
    proposed = make_deal(
        db,
        campaign,
        make_influencer(db, make_user(Role.influencer), "one"),
        status=DealStatus.proposed,
    )
    accepted = make_deal(db, campaign, make_influencer(db, make_user(Role.influencer), "two"))

    r = client_for(owner).post(f"/api/v1/campaigns/{campaign.id}/status", json={"action": "cancel"})
    assert r.status_code == 200
    db.expire_all()
    assert db.get(type(proposed), proposed.id).status == DealStatus.withdrawn
    assert db.get(type(accepted), accepted.id).status == DealStatus.ended


def test_update_campaign(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    owner = make_user(Role.business_owner)
    business, branch = make_business(db, owner)
    campaign = make_campaign(db, business, [branch], owner)
    c = client_for(owner)

    r = c.patch(
        f"/api/v1/campaigns/{campaign.id}",
        json={
            "title": "Evening rush",
            "target_locality_ids": [str(locality(db, "KPHB").id)],
            "min_bill_paise": 30000,
            "niches": ["food", "lifestyle", "food"],
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["title"] == "Evening rush"
    assert [loc["name"] for loc in body["target_localities"]] == ["KPHB"]
    assert body["min_bill_paise"] == 30000
    assert body["niches"] == ["food", "lifestyle"]

    r = c.patch(f"/api/v1/campaigns/{campaign.id}", json={"min_bill_paise": None})
    assert r.json()["min_bill_paise"] is None
    r = c.patch(
        f"/api/v1/campaigns/{campaign.id}",
        json={"ends_at": (campaign.starts_at - timedelta(days=1)).isoformat()},
    )
    assert r.status_code == 422


def test_issue_block_reasons(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    owner = make_user(Role.business_owner)
    business, branch = make_business(db, owner)
    campaign = make_campaign(db, business, [branch], owner)
    c = client_for(owner)
    url = f"/api/v1/campaigns/{campaign.id}"
    assert c.get(url).json()["issue_block_reason"] is None

    clock.advance(timedelta(days=31))
    assert client_for(owner).get(url).json()["issue_block_reason"] == "ended"
    clock.reset()

    business.status = BusinessStatus.suspended
    db.commit()
    assert c.get(url).json()["issue_block_reason"] == "business_suspended"

    future = make_campaign(
        db,
        business,
        [branch],
        owner,
        starts_at=clock.now() + timedelta(days=2),
        ends_at=clock.now() + timedelta(days=9),
    )
    business.status = BusinessStatus.active
    db.commit()
    assert c.get(f"/api/v1/campaigns/{future.id}").json()["issue_block_reason"] == "not_started"
    assert db.scalar(select(Campaign).where(Campaign.id == future.id)) is not None
