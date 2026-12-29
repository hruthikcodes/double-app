from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, Notification
from app.models.enums import CampaignStatus, DealStatus, Role
from tests.conftest import ClientFor, MakeUser
from tests.factories import make_business, make_campaign, make_deal, make_influencer


def _setup(db: Session, make_user: MakeUser, **campaign_overrides: object):
    owner = make_user(Role.business_owner, full_name="Mona Owner")
    business, branch = make_business(db, owner)
    campaign = make_campaign(db, business, [branch], owner, **campaign_overrides)
    inf_user = make_user(Role.influencer, full_name="Raj")
    influencer = make_influencer(db, inf_user, "foodieraj")
    return owner, business, branch, campaign, inf_user, influencer


def _notes(db: Session, user_id: object) -> list[str]:
    return list(
        db.scalars(
            select(Notification.type)
            .where(Notification.user_id == user_id)
            .order_by(Notification.created_at)
        )
    )


def test_propose_counter_accept_flow(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    owner, _, _, campaign, inf_user, influencer = _setup(db, make_user)
    biz = client_for(owner)
    inf = client_for(inf_user)

    r = biz.post(
        f"/api/v1/campaigns/{campaign.id}/deals",
        json={"influencer_id": str(influencer.id), "message": "Loved your biryani reel!"},
    )
    assert r.status_code == 201, r.text
    deal = r.json()
    assert (deal["status"], deal["commission_bps"], deal["awaiting"]) == (
        "proposed",
        1000,
        "influencer",
    )
    assert deal["slug"] is None and deal["offer_url"] is None
    assert deal["campaign"]["branch_areas"] == ["Chandanagar"]
    assert _notes(db, inf_user.id) == ["deal_proposed"]
    did = deal["id"]

    # The influencer sees it; others can't.
    assert inf.get("/api/v1/deals").json()["total"] == 1
    stranger = client_for(make_user(Role.influencer))
    assert stranger.get("/api/v1/deals").json()["total"] == 0
    assert stranger.get(f"/api/v1/deals/{did}").status_code == 403
    assert client_for(make_user(Role.business_staff)).get(f"/api/v1/deals/{did}").status_code == 403
    assert client_for(make_user(Role.business_staff)).get("/api/v1/deals").status_code == 403

    # Business can't accept its own proposal or counter it.
    assert biz.post(f"/api/v1/deals/{did}/accept", json={}).status_code == 409
    assert biz.post(f"/api/v1/deals/{did}/counter", json={"commission_bps": 900}).status_code == 403

    # Influencer counters at 12%.
    r = inf.post(
        f"/api/v1/deals/{did}/counter",
        json={"commission_bps": 1200, "message": "12% and it's a deal"},
    )
    assert r.status_code == 200, r.text
    assert (r.json()["status"], r.json()["commission_bps"], r.json()["awaiting"]) == (
        "countered",
        1200,
        "business",
    )
    assert _notes(db, owner.id) == ["deal_countered"]
    # Influencer can't accept their own counter.
    assert inf.post(f"/api/v1/deals/{did}/accept", json={}).status_code == 409

    # Business accepts the counter → offer link is live.
    r = biz.post(f"/api/v1/deals/{did}/accept", json={})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "accepted"
    assert body["commission_bps"] == 1200
    assert body["slug"] == "cafe-mocha-x-foodieraj"
    assert body["offer_url"] == "http://testserver/o/cafe-mocha-x-foodieraj"
    assert body["accepted_at"] is not None
    assert body["awaiting"] is None
    assert _notes(db, inf_user.id) == ["deal_proposed", "deal_accepted"]

    events = body["events"]
    assert [(e["type"], e["actor_side"]) for e in events] == [
        ("proposed", "business"),
        ("countered", "influencer"),
        ("accepted", "business"),
    ]
    assert events[0]["payload"]["message"] == "Loved your biryani reel!"
    assert events[1]["payload"]["previous"]["commission_bps"] == 1000
    assert events[1]["payload"]["commission_bps"] == 1200
    assert events[0]["actor_name"] == "Mona Owner"

    actions = db.scalars(
        select(AuditLog.action).where(AuditLog.entity_type == "deal").order_by(AuditLog.created_at)
    ).all()
    assert list(actions) == ["deal.proposed", "deal.countered", "deal.accepted"]

    # Can't invite the same influencer again while the deal is open.
    r = biz.post(
        f"/api/v1/campaigns/{campaign.id}/deals", json={"influencer_id": str(influencer.id)}
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "already_invited"

    # End the deal; then a fresh proposal is allowed and gets a new slug on acceptance.
    assert inf.post(f"/api/v1/deals/{did}/end", json={}).status_code == 403
    r = biz.post(f"/api/v1/deals/{did}/end", json={"message": "Campaign wrap"})
    assert r.json()["status"] == "ended"
    r = biz.post(
        f"/api/v1/campaigns/{campaign.id}/deals", json={"influencer_id": str(influencer.id)}
    )
    assert r.status_code == 201
    r = inf.post(f"/api/v1/deals/{r.json()['id']}/accept", json={})
    assert r.json()["slug"] == "cafe-mocha-x-foodieraj-2"


def test_decline_and_withdraw(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    owner, _, _, campaign, inf_user, influencer = _setup(db, make_user)
    biz, inf = client_for(owner), client_for(inf_user)
    deal = make_deal(db, campaign, influencer, status=DealStatus.proposed)

    assert biz.post(f"/api/v1/deals/{deal.id}/decline", json={}).status_code == 403
    assert inf.post(f"/api/v1/deals/{deal.id}/withdraw", json={}).status_code == 403
    r = inf.post(f"/api/v1/deals/{deal.id}/decline", json={"message": "Fully booked this month"})
    assert r.status_code == 200
    assert r.json()["status"] == "declined"
    assert _notes(db, owner.id) == ["deal_declined"]
    assert inf.post(f"/api/v1/deals/{deal.id}/accept", json={}).status_code == 409

    other = make_influencer(db, make_user(Role.influencer), "hydfoodie")
    deal2 = make_deal(db, campaign, other, status=DealStatus.proposed)
    r = biz.post(f"/api/v1/deals/{deal2.id}/withdraw", json={})
    assert r.json()["status"] == "withdrawn"
    assert biz.post(f"/api/v1/deals/{deal2.id}/withdraw", json={}).status_code == 409

    # After a decline the business may invite the same influencer again.
    r = biz.post(
        f"/api/v1/campaigns/{campaign.id}/deals", json={"influencer_id": str(influencer.id)}
    )
    assert r.status_code == 201


def test_proposal_validation(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    owner, business, branch, campaign, inf_user, influencer = _setup(db, make_user)
    biz = client_for(owner)
    url = f"/api/v1/campaigns/{campaign.id}/deals"

    pending = make_influencer(db, make_user(Role.influencer), "newbie", verified=False)
    r = biz.post(url, json={"influencer_id": str(pending.id)})
    assert (r.status_code, r.json()["error"]["code"]) == (422, "influencer_not_verified")

    r = biz.post(url, json={"influencer_id": str(influencer.id), "budget_paise": 10_000_000})
    assert r.status_code == 422

    r = biz.post(url, json={"influencer_id": str(influencer.id), "commission_bps": 1500})
    deal_id = r.json()["id"]
    assert r.json()["commission_bps"] == 1500
    inf = client_for(inf_user)
    assert inf.post(f"/api/v1/deals/{deal_id}/counter", json={}).status_code == 422
    r = inf.post(f"/api/v1/deals/{deal_id}/counter", json={"commission_bps": 1500})
    assert r.status_code == 422  # same terms
    r = inf.post(f"/api/v1/deals/{deal_id}/counter", json={"budget_paise": 200000})
    assert (r.json()["status"], r.json()["budget_paise"]) == ("countered", 200000)

    closed = make_campaign(db, business, [branch], owner, status=CampaignStatus.cancelled)
    r = biz.post(f"/api/v1/campaigns/{closed.id}/deals", json={"influencer_id": str(influencer.id)})
    assert (r.status_code, r.json()["error"]["code"]) == (409, "campaign_closed")


def test_managed_campaign_deals(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    owner, business, branch, _, inf_user, influencer = _setup(db, make_user)
    admin = make_user(Role.admin, full_name="NextBanyan Team")
    managed = make_campaign(db, business, [branch], admin, is_managed=True, title="Managed")
    adm = client_for(admin)

    r = adm.post(
        f"/api/v1/campaigns/{managed.id}/deals", json={"influencer_id": str(influencer.id)}
    )
    assert r.status_code == 201
    did = r.json()["id"]
    client_for(inf_user).post(f"/api/v1/deals/{did}/counter", json={"commission_bps": 1100})
    # Both the owner and the admin who runs the campaign hear about the counter.
    assert _notes(db, owner.id) == ["deal_countered"]
    assert _notes(db, admin.id) == ["deal_countered"]
    r = adm.post(f"/api/v1/deals/{did}/accept", json={})
    assert r.json()["status"] == "accepted"
    assert [e["actor_side"] for e in r.json()["events"]] == ["admin", "influencer", "admin"]
    # The owner can see the managed deal.
    assert client_for(owner).get(f"/api/v1/deals/{did}").status_code == 200
    assert client_for(owner).get("/api/v1/deals").json()["total"] == 1


def test_deal_lists_are_scoped(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    owner, _, _, campaign, inf_user, influencer = _setup(db, make_user)
    make_deal(db, campaign, influencer)
    rival = make_user(Role.business_owner)
    rb, rbranch = make_business(db, rival, name="Rival", branch_area="Miyapur")
    rival_campaign = make_campaign(db, rb, [rbranch], rival)
    make_deal(db, rival_campaign, make_influencer(db, make_user(Role.influencer), "other"))

    assert client_for(owner).get("/api/v1/deals").json()["total"] == 1
    assert client_for(rival).get("/api/v1/deals").json()["total"] == 1
    assert client_for(inf_user).get("/api/v1/deals").json()["total"] == 1
    assert client_for(make_user(Role.admin)).get("/api/v1/deals").json()["total"] == 2
    r = client_for(owner).get(f"/api/v1/campaigns/{rival_campaign.id}/deals")
    assert r.status_code == 403
    r = client_for(owner).get("/api/v1/deals", params={"status": "accepted"})
    assert r.json()["items"][0]["influencer"]["handle"] == "foodieraj"
