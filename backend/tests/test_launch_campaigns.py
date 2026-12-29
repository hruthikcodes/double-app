"""Launch Campaigns: planning, access, launching and the page mix (LocalPulse brief §2–§7)."""

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.models import AuditLog, Business, LaunchBooking, Notification, User
from app.models.enums import BusinessCategory, Role
from tests.conftest import ClientFor, MakeUser
from tests.factories import launch_payload, make_page


def _brand(
    db: Session, make_user: MakeUser, name: str = "Sunrise Pictures"
) -> tuple[User, Business]:
    owner = make_user(Role.business_owner, full_name="Priya PR")
    business = Business(owner_user_id=owner.id, name=name, category=BusinessCategory.film)
    db.add(business)
    db.commit()
    return owner, business


def _pages(db: Session, make_user: MakeUser, n: int, prefix: str = "memes", **kw: object) -> list:
    return [make_page(db, make_user(Role.influencer), f"{prefix}{i}", **kw) for i in range(n)]


def _create(client: TestClient, **overrides: object) -> dict:
    res = client.post("/api/v1/launch/campaigns", json=launch_payload(**overrides))
    assert res.status_code == 201, res.text
    return res.json()


def test_templates_are_public(client: TestClient) -> None:
    res = client.get("/api/v1/launch/templates")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["fee_bps"] == 2000 and body["offer_expiry_hours"] == 24
    movie = next(i for i in body["industries"] if i["industry"] == "movie")
    assert movie["measurement"] == "Ticket-link clicks"
    assert movie["bonus_metric"] == "link_clicks" and movie["bonus_threshold"] == 100
    assert sum(m["share_bps"] for m in movie["mix"]) == 10_000
    assert any("ASCI" in g for g in movie["guidelines"])
    waves = {w["key"]: w for w in body["wave_templates"]}
    assert [s["day_offset"] for s in waves["movie_release"]["steps"]] == [-15, -7, -3, 0, 3]
    assert len(body["account_types"]) == 9
    assert [a["value"] for a in body["account_types"] if a["is_design"]] == ["designer"]


def test_create_draft_with_plan_totals(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    owner, business = _brand(db, make_user)
    body = _create(client_for(owner))
    assert body["status"] == "draft" and body["business_id"] == str(business.id)
    assert body["fee_bps"] == 2000 and body["is_managed"] is False
    assert body["plan"] == {
        "pages": 10,
        "designs": 0,
        "design_paise": 0,
        "base_paise": 3_500_000,
        "bonus_paise": 500_000,
        "creator_paise": 4_000_000,
        "fee_paise": 1_000_000,
        "total_paise": 5_000_000,
    }
    assert body["bonus_condition"] == "100 valid ticket-link clicks in 24 hours after posting"
    assert body["lines"][0]["open_slots"] == 10 and body["lines"][0]["label"] == "Meme pages"
    assert body["waves"][0]["name"] == "Opening weekend"
    assert body["spend"]["earned_total_paise"] == 0
    actions = set(db.scalars(select(AuditLog.action)))
    assert "launch.created" in actions


def test_validation(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    owner, _ = _brand(db, make_user)
    c = client_for(owner)
    now = clock.now()
    bad = [
        {"bonus_metric": "none"},  # bonuses set but nothing earns them
        {"destination_url": None},  # link-click bonus needs a link
        {"bonus_threshold": None},
        {"target_states": ["Atlantis"]},
        {
            "lines": [
                {"wave": 3, "account_type": "meme_page", "pages_needed": 1, "base_paise": 100_000}
            ]
        },
        {"lines": [{"wave": 0, "account_type": "meme_page", "pages_needed": 1, "base_paise": 50}]},
        {
            "waves": [
                {"name": "x", "publish_from": now.isoformat(), "publish_until": now.isoformat()}
            ]
        },
        {"languages": ["klingon"]},
    ]
    for override in bad:
        res = c.post("/api/v1/launch/campaigns", json=launch_payload(**override))
        assert res.status_code == 422, (override, res.text)


def test_access_rules(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    owner, _ = _brand(db, make_user)
    cid = _create(client_for(owner))["id"]
    other_owner, _ = _brand(db, make_user, "Other Studio")
    assert client_for(other_owner).get(f"/api/v1/launch/campaigns/{cid}").status_code == 403
    assert client_for(other_owner).get("/api/v1/launch/campaigns").json()["total"] == 0
    for role in (Role.influencer, Role.business_staff):
        c = client_for(make_user(role))
        assert c.get(f"/api/v1/launch/campaigns/{cid}").status_code == 403
        assert c.post("/api/v1/launch/campaigns", json=launch_payload()).status_code == 403
        assert (
            c.post(
                "/api/v1/launch/recommend", json={"budget_paise": 5_000_000, "industry": "movie"}
            ).status_code
            == 403
        )
    assert client_for(None).get("/api/v1/launch/campaigns").status_code == 401
    admin = client_for(make_user(Role.admin))
    assert admin.get(f"/api/v1/launch/campaigns/{cid}").status_code == 200
    assert admin.get("/api/v1/launch/campaigns").json()["total"] == 1
    # Owners without a business are told to set one up.
    lonely = client_for(make_user(Role.business_owner))
    assert (
        lonely.post("/api/v1/launch/campaigns", json=launch_payload()).json()["error"]["code"]
        == "no_business"
    )


def test_admin_runs_managed_campaigns(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    owner, business = _brand(db, make_user)
    admin = client_for(make_user(Role.admin))
    res = admin.post("/api/v1/launch/campaigns", json=launch_payload())
    assert res.status_code == 422  # must name the brand
    body = _create(admin, business_id=str(business.id))
    assert body["is_managed"] is True
    assert client_for(owner).get(f"/api/v1/launch/campaigns/{body['id']}").status_code == 200


def test_recommend_a_mix_within_budget(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    owner, _ = _brand(db, make_user)
    # Three meme pages listing rates make their median the price; other types use defaults.
    for i, rate in enumerate((300_000, 320_000, 400_000)):
        make_page(db, make_user(Role.influencer), f"rated{i}", rate_post_paise=rate)
    res = client_for(owner).post(
        "/api/v1/launch/recommend",
        json={
            "budget_paise": 50_000_000,
            "industry": "movie",
            "wave_weights": [40, 60],
            "languages": ["telugu"],
        },
    )
    assert res.status_code == 200, res.text
    rec = res.json()
    assert rec["fee_bps"] == 2000
    assert rec["plan"]["total_paise"] <= 50_000_000
    assert rec["plan"]["total_paise"] > 49_000_000  # spends nearly all of it
    assert {line["wave"] for line in rec["lines"]} == {0, 1}
    meme = next(line for line in rec["lines"] if line["account_type"] == "meme_page")
    assert meme["base_paise"] == 320_000 and meme["price_source"] == "rates"
    assert meme["bonus_paise"] == 45_000
    assert meme["available_pages"] == 3
    college = next(line for line in rec["lines"] if line["account_type"] == "college_page")
    assert college["price_source"] == "default" and college["available_pages"] == 0
    assert any("No verified college pages" in n for n in rec["notes"])

    tiny = client_for(owner).post(
        "/api/v1/launch/recommend", json={"budget_paise": 100_000, "industry": "movie"}
    )
    assert tiny.json()["lines"] == [] and "doesn't cover one page" in tiny.json()["notes"][0]

    no_bonus = (
        client_for(owner)
        .post(
            "/api/v1/launch/recommend",
            json={"budget_paise": 5_000_000, "industry": "cosmetics", "include_bonus": False},
        )
        .json()
    )
    assert all(line["bonus_paise"] == 0 for line in no_bonus["lines"])


def test_launch_sends_offers_to_the_best_eligible_pages(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    admin = make_user(Role.admin)
    owner, _ = _brand(db, make_user)
    c = client_for(owner)
    # Eligible: Telugu meme pages, verified, ownership confirmed. Best local audience ranks first.
    local = make_page(db, make_user(Role.influencer), "hyd.local", cities={"Hyderabad": 8000})
    national = make_page(
        db,
        make_user(Role.influencer),
        "india.memes",
        cities={"Mumbai": 3000, "Delhi": 3000, "Hyderabad": 300},
        median_reach=900_000,
        follower_count=2_000_000,
    )
    _pages(db, make_user, 2, prefix="tg")
    # Not eligible for various reasons:
    make_page(db, make_user(Role.influencer), "no.owner", ownership=False)
    make_page(db, make_user(Role.influencer), "tamil.memes", languages=("tamil",))
    make_page(db, make_user(Role.influencer), "edgy.memes", content_rating="mature")
    make_page(db, make_user(Role.influencer), "a.movie.page", account_type="movie_page")
    make_page(db, make_user(Role.influencer), "pending.memes", verified=False)

    cid = _create(c)["id"]
    matches = c.get(
        f"/api/v1/launch/campaigns/{cid}/lines/"
        f"{c.get(f'/api/v1/launch/campaigns/{cid}').json()['lines'][0]['id']}/matches"
    ).json()
    handles = [m["handle"] for m in matches]
    assert set(handles) == {"hyd.local", "india.memes", "tg0", "tg1"}
    assert handles.index("hyd.local") < handles.index("india.memes")
    top = matches[0]
    assert top["handle"] == "hyd.local"
    assert "of followers in Telangana" in top["explanation"]
    assert "Telugu" in top["explanation"] and "self-reported" in top["explanation"]

    assert (
        c.post(
            f"/api/v1/launch/campaigns/{cid}/launch", json={"accept_declarations": False}
        ).status_code
        == 422
    )
    res = c.post(f"/api/v1/launch/campaigns/{cid}/launch", json={"accept_declarations": True})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "active" and body["declarations_accepted_at"] is not None
    assert body["counts"]["offered"] == 4  # only 4 eligible pages for 10 slots
    assert body["lines"][0]["offered"] == 4 and body["lines"][0]["open_slots"] == 6

    offered = {
        b.influencer_id: b
        for b in db.scalars(select(LaunchBooking).where(LaunchBooking.campaign_id == cid))
    }
    assert local.id in offered and national.id in offered
    booking = offered[local.id]
    assert (booking.base_paise, booking.bonus_paise, booking.source) == (350_000, 50_000, "match")
    expected = clock.now() + timedelta(hours=24)
    assert abs((booking.offer_expires_at - expected).total_seconds()) < 60
    note = db.scalar(select(Notification).where(Notification.user_id == local.user_id))
    assert note is not None and note.type == "launch_offer"
    assert "₹3,500 + ₹500 bonus" in note.title
    assert "100 valid ticket-link clicks" in note.body
    admin_notes = set(db.scalars(select(Notification.type).where(Notification.user_id == admin.id)))
    assert "launch_live" in admin_notes

    # A draft-only edit is refused now; text edits still work.
    assert c.put(f"/api/v1/launch/campaigns/{cid}", json=launch_payload()).status_code == 409
    res = c.patch(f"/api/v1/launch/campaigns/{cid}", json={"brief": "New angle"})
    assert res.status_code == 200 and res.json()["brief"] == "New angle"
    assert (
        c.post(
            f"/api/v1/launch/campaigns/{cid}/launch", json={"accept_declarations": True}
        ).status_code
        == 409
    )


def test_launch_guards(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    owner, _ = _brand(db, make_user)
    c = client_for(owner)
    over = _create(c, budget_paise=4_000_000)  # cap ₹50,000 > ₹40,000 budget
    res = c.post(
        f"/api/v1/launch/campaigns/{over['id']}/launch", json={"accept_declarations": True}
    )
    assert res.status_code == 409 and res.json()["error"]["code"] == "over_budget"

    now = clock.now()
    past = _create(
        c,
        waves=[
            {
                "name": "Yesterday",
                "publish_from": (now - timedelta(days=2)).isoformat(),
                "publish_until": (now + timedelta(hours=1)).isoformat(),
            }
        ],
    )
    res = c.post(
        f"/api/v1/launch/campaigns/{past['id']}/launch", json={"accept_declarations": True}
    )
    assert res.status_code == 409 and res.json()["error"]["code"] == "wave_past"


def test_replace_draft_and_waves(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    owner, _ = _brand(db, make_user)
    c = client_for(owner)
    cid = _create(c)["id"]
    release = clock.now() + timedelta(days=20)
    waves = [
        {
            "name": name,
            "publish_from": (release + timedelta(days=d)).isoformat(),
            "publish_until": (release + timedelta(days=d, hours=23)).isoformat(),
        }
        for name, d in (("Announcement memes", -15), ("Opening-day promotions", 0))
    ]
    lines = [
        {
            "wave": 0,
            "account_type": "meme_page",
            "pages_needed": 5,
            "base_paise": 350_000,
            "bonus_paise": 50_000,
        },
        {
            "wave": 1,
            "account_type": "movie_page",
            "pages_needed": 3,
            "base_paise": 600_000,
            "bonus_paise": 85_000,
        },
    ]
    res = c.put(
        f"/api/v1/launch/campaigns/{cid}",
        json=launch_payload(waves=waves, lines=lines, launch_date=release.isoformat()),
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert [w["name"] for w in body["waves"]] == ["Announcement memes", "Opening-day promotions"]
    assert body["plan"]["pages"] == 8
    assert body["lines"][1]["wave_id"] == body["waves"][1]["id"]
    assert body["starts_at"] < body["ends_at"]


def test_add_pages_after_launch_and_line_limits(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    owner, _ = _brand(db, make_user)
    c = client_for(owner)
    _pages(db, make_user, 3, prefix="tg")
    make_page(db, make_user(Role.influencer), "city.hyd", account_type="city_page")
    cid = _create(
        c,
        lines=[
            {
                "wave": 0,
                "account_type": "meme_page",
                "pages_needed": 2,
                "base_paise": 350_000,
                "bonus_paise": 50_000,
            }
        ],
    )["id"]
    body = c.post(
        f"/api/v1/launch/campaigns/{cid}/launch", json={"accept_declarations": True}
    ).json()
    line_id, wave_id = body["lines"][0]["id"], body["waves"][0]["id"]
    assert body["counts"]["offered"] == 2

    res = c.patch(f"/api/v1/launch/campaigns/{cid}/lines/{line_id}", json={"pages_needed": 1})
    assert res.status_code == 409 and res.json()["error"]["code"] == "below_booked"
    res = c.patch(f"/api/v1/launch/campaigns/{cid}/lines/{line_id}", json={"pages_needed": 3})
    assert res.status_code == 200 and res.json()["counts"]["offered"] == 3

    res = c.post(
        f"/api/v1/launch/campaigns/{cid}/lines",
        json={
            "wave_id": wave_id,
            "account_type": "city_page",
            "pages_needed": 1,
            "base_paise": 450_000,
        },
    )
    assert res.status_code == 200, res.text
    assert res.json()["counts"]["offered"] == 4
    res = c.post(
        f"/api/v1/launch/campaigns/{cid}/lines",
        json={
            "wave_id": wave_id,
            "account_type": "news_page",
            "pages_needed": 100,
            "base_paise": 500_000,
        },
    )
    assert res.status_code == 409 and res.json()["error"]["code"] == "over_budget"


def test_hand_picked_invites(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    owner, _ = _brand(db, make_user)
    c = client_for(owner)
    picked = make_page(db, make_user(Role.influencer), "picked")
    unowned = make_page(db, make_user(Role.influencer), "unowned", ownership=False)
    movie = make_page(db, make_user(Role.influencer), "movie.buff", account_type="movie_page")
    body = _create(
        c,
        lines=[
            {
                "wave": 0,
                "account_type": "meme_page",
                "pages_needed": 1,
                "base_paise": 350_000,
                "bonus_paise": 50_000,
            }
        ],
    )
    cid, line_id = body["id"], body["lines"][0]["id"]
    url = f"/api/v1/launch/campaigns/{cid}/lines/{line_id}/invites"
    assert c.post(url, json={"influencer_ids": [str(picked.id)]}).status_code == 409  # draft

    # Launch with the slot filled by the auto-matcher, then widen the line and hand-pick.
    c.post(f"/api/v1/launch/campaigns/{cid}/launch", json={"accept_declarations": True})
    c.patch(f"/api/v1/launch/campaigns/{cid}/lines/{line_id}", json={"pages_needed": 3})
    res = c.post(url, json={"influencer_ids": [str(picked.id), str(unowned.id), str(movie.id)]})
    assert res.status_code == 200, res.text
    result = res.json()
    reasons = {s["handle"]: s["reason"] for s in result["skipped"]}
    assert reasons["picked"] == "Already asked for this wave."  # the matcher got there first
    assert "confirmed they run this page" in reasons["unowned"]
    assert "different kind of account" in reasons["movie.buff"]


def test_saved_groups_and_rebooking(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    owner, business = _brand(db, make_user)
    c = client_for(owner)
    # Launch with no eligible pages yet: every slot stays open.
    body = _create(
        c,
        lines=[
            {
                "wave": 0,
                "account_type": "meme_page",
                "pages_needed": 3,
                "base_paise": 350_000,
                "bonus_paise": 50_000,
            }
        ],
    )
    cid, line_id = body["id"], body["lines"][0]["id"]
    assert (
        c.post(f"/api/v1/launch/campaigns/{cid}/launch", json={"accept_declarations": True}).json()[
            "counts"
        ]["offered"]
        == 0
    )

    pages = _pages(db, make_user, 3, prefix="fav")
    res = c.post(
        "/api/v1/launch/groups",
        json={"name": "Opening weekend stars", "influencer_ids": [str(p.id) for p in pages]},
    )
    assert res.status_code == 201, res.text
    group = res.json()
    assert [p["handle"] for p in group["pages"]] == ["fav0", "fav1", "fav2"]
    dup = {"name": "Opening weekend stars", "influencer_ids": [str(pages[0].id)]}
    assert c.post("/api/v1/launch/groups", json=dup).status_code == 409
    other, _ = _brand(db, make_user, "Rival")
    assert client_for(other).delete(f"/api/v1/launch/groups/{group['id']}").status_code == 403
    rival_invite = client_for(other).post(
        f"/api/v1/launch/campaigns/{cid}/lines/{line_id}/invites", json={"group_id": group["id"]}
    )
    assert rival_invite.status_code == 403

    res = c.post(
        f"/api/v1/launch/campaigns/{cid}/lines/{line_id}/invites", json={"group_id": group["id"]}
    )
    assert res.status_code == 200, res.text
    assert res.json()["invited"] == 3 and res.json()["open_slots"] == 0
    sources = set(db.scalars(select(LaunchBooking.source).where(LaunchBooking.campaign_id == cid)))
    assert sources == {"saved_group"}

    assert c.get("/api/v1/launch/groups").json()[0]["name"] == "Opening weekend stars"
    assert c.delete(f"/api/v1/launch/groups/{group['id']}").status_code == 204
    admin = client_for(make_user(Role.admin))
    assert admin.get(f"/api/v1/launch/groups?business_id={business.id}").json() == []
    assert admin.get("/api/v1/launch/groups").status_code == 422  # admins name the business


def test_cancel_withdraws_offers(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    owner, _ = _brand(db, make_user)
    c = client_for(owner)
    pages = _pages(db, make_user, 2, prefix="tg")
    cid = _create(c)["id"]
    c.post(f"/api/v1/launch/campaigns/{cid}/launch", json={"accept_declarations": True})
    res = c.post(f"/api/v1/launch/campaigns/{cid}/cancel")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "cancelled" and body["counts"]["withdrawn"] == 2
    types = set(
        db.scalars(select(Notification.type).where(Notification.user_id == pages[0].user_id))
    )
    assert "launch_withdrawn" in types
    assert c.post(f"/api/v1/launch/campaigns/{cid}/cancel").status_code == 409
