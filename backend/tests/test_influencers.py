from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, InfluencerProfile, Notification
from app.models.enums import Role, VerificationStatus
from tests.conftest import ClientFor, MakeUser
from tests.factories import PNG_BYTES, city, locality, make_influencer, seen

PROFILE = {
    "display_name": "Foodie Raj",
    "handle": "@FoodieRaj",
    "platform": "instagram",
    "profile_url": "https://instagram.com/foodieraj",
    "niches": ["food", "lifestyle"],
    "follower_count": 24000,
    "bio": "Hyderabad food walks",
}


def _audience(db: Session) -> dict:
    return {
        "cities": [{"city_id": str(city(db).id), "share_bps": 6400}],
        "localities": [
            {"locality_id": str(locality(db, "Chandanagar").id), "share_bps": 1800},
            {"locality_id": str(locality(db, "Miyapur").id), "share_bps": 900},
        ],
        "ages": [
            {"bracket": "18-24", "share_bps": 4000},
            {"bracket": "25-34", "share_bps": 3100},
        ],
    }


def test_influencer_onboarding(client_for: ClientFor, make_user: MakeUser, db: Session) -> None:
    admin = make_user(Role.admin)
    c = client_for(make_user(Role.influencer))
    assert c.get("/api/v1/influencers/me").json()["error"]["code"] == "no_profile"

    res = c.post("/api/v1/influencers/me", json=PROFILE)
    assert res.status_code == 201, res.text
    profile = res.json()
    assert profile["handle"] == "foodieraj"
    assert profile["verification_status"] == "pending"
    assert profile["has_insights"] is False
    assert c.post("/api/v1/influencers/me", json=PROFILE).status_code == 409

    res = c.put("/api/v1/influencers/me/audience", json=_audience(db))
    assert res.status_code == 200, res.text
    aud = res.json()["audience"]
    assert aud["localities"][0]["locality_name"] == "Chandanagar"
    assert [a["bracket"] for a in aud["ages"]] == ["18-24", "25-34"]

    res = c.post(
        "/api/v1/influencers/me/insights", files={"file": ("insights.png", PNG_BYTES, "image/png")}
    )
    assert res.status_code == 200, res.text
    assert res.json()["has_insights"] is True and res.json()["submitted_at"] is not None

    note = db.scalar(select(Notification).where(Notification.user_id == admin.id))
    assert note is not None and note.type == "verification_requested"
    me = c.get("/api/v1/auth/me").json()["influencer"]
    assert me["handle"] == "foodieraj" and me["has_audience"] is True


def test_handle_must_be_unique(client_for: ClientFor, make_user: MakeUser) -> None:
    first = client_for(make_user(Role.influencer))
    assert first.post("/api/v1/influencers/me", json=PROFILE).status_code == 201
    second = client_for(make_user(Role.influencer))
    res = second.post("/api/v1/influencers/me", json=PROFILE | {"handle": "foodieraj"})
    assert res.status_code == 409 and res.json()["error"]["code"] == "handle_taken"
    avail = second.get("/api/v1/influencers/handle-available", params={"handle": "FoodieRaj"})
    assert avail.json() == {"handle": "foodieraj", "available": False}
    mine = first.get("/api/v1/influencers/handle-available", params={"handle": "foodieraj"})
    assert mine.json()["available"] is True  # your own handle counts as available
    for handle, status in (("_food.raj_", 200), (".foodraj", 422), ("foodraj.", 422)):
        res = second.get("/api/v1/influencers/handle-available", params={"handle": handle})
        assert res.status_code == status, handle  # what Instagram allows
    assert (
        second.get("/api/v1/influencers/handle-available", params={"handle": "a b"}).status_code
        == 422
    )


def test_audience_validation(client_for: ClientFor, make_user: MakeUser, db: Session) -> None:
    c = client_for(make_user(Role.influencer))
    c.post("/api/v1/influencers/me", json=PROFILE)
    too_much = _audience(db)
    too_much["ages"] = [
        {"bracket": "18-24", "share_bps": 6000},
        {"bracket": "25-34", "share_bps": 4500},
    ]
    res = c.put("/api/v1/influencers/me/audience", json=too_much)
    assert res.status_code == 422
    assert "105%" in res.json()["error"]["message"]

    dup = _audience(db)
    dup["localities"].append(dup["localities"][0])
    assert c.put("/api/v1/influencers/me/audience", json=dup).status_code == 422

    unknown = _audience(db)
    unknown["cities"][0]["city_id"] = unknown["localities"][0]["locality_id"]
    assert c.put("/api/v1/influencers/me/audience", json=unknown).status_code == 422

    negative = _audience(db)
    negative["cities"][0]["share_bps"] = -1
    assert c.put("/api/v1/influencers/me/audience", json=negative).status_code == 422

    exact = _audience(db)
    exact["ages"] = [{"bracket": "18-24", "share_bps": 10000}, {"bracket": "45+", "share_bps": 0}]
    res = c.put("/api/v1/influencers/me/audience", json=exact)
    assert res.status_code == 200
    assert res.json()["audience"]["ages"] == [{"bracket": "18-24", "share_bps": 10000}]


def test_audience_change_sends_verified_profile_back_to_queue(
    client_for: ClientFor, make_user: MakeUser, db: Session
) -> None:
    user = make_user(Role.influencer)
    profile = make_influencer(db, user, "verified_one")
    c = client_for(user)
    same = c.put(
        "/api/v1/influencers/me/audience",
        json={
            "cities": [{"city_id": str(city(db).id), "share_bps": 6400}],
            "localities": [
                {"locality_id": str(locality(db, "Chandanagar").id), "share_bps": 1800},
                {"locality_id": str(locality(db, "Miyapur").id), "share_bps": 600},
            ],
            "ages": [
                {"bracket": "18-24", "share_bps": 4000},
                {"bracket": "25-34", "share_bps": 3100},
                {"bracket": "35-44", "share_bps": 1500},
            ],
        },
    )
    assert same.json()["verification_status"] == "verified"  # unchanged data: still verified
    changed = c.put("/api/v1/influencers/me/audience", json=_audience(db))
    assert changed.json()["verification_status"] == "pending"
    db.refresh(profile)
    assert profile.verification_status == VerificationStatus.pending


def test_insights_upload_rules_and_privacy(
    client_for: ClientFor, make_user: MakeUser, db: Session
) -> None:
    owner_user = make_user(Role.influencer)
    c = client_for(owner_user)
    c.post("/api/v1/influencers/me", json=PROFILE)
    text = c.post(
        "/api/v1/influencers/me/insights", files={"file": ("x.png", b"not an image", "image/png")}
    )
    assert text.status_code == 415
    big = PNG_BYTES + b"\x00" * (5 * 1024 * 1024)
    assert (
        c.post(
            "/api/v1/influencers/me/insights", files={"file": ("x.png", big, "image/png")}
        ).status_code
        == 413
    )
    damaged = c.post(
        "/api/v1/influencers/me/insights",
        files={"file": ("x.png", PNG_BYTES[:-20], "image/png")},
    )
    assert damaged.status_code == 422 and damaged.json()["error"]["code"] == "damaged_image"
    webp = b"RIFF\x2c\x00\x00\x00WEBPVP8 \x20\x00\x00\x00" + b"\x00" * 32
    assert (
        c.post(
            "/api/v1/influencers/me/insights", files={"file": ("x.webp", webp, "image/webp")}
        ).status_code
        == 200
    )
    ok = c.post(
        "/api/v1/influencers/me/insights", files={"file": ("x.png", PNG_BYTES, "image/png")}
    )
    profile_id = ok.json()["id"]

    mine = c.get(f"/api/v1/influencers/{profile_id}/insights")
    assert mine.status_code == 200 and mine.content == PNG_BYTES
    assert mine.headers["content-type"] == "image/png"
    assert "no-store" in mine.headers["cache-control"]

    other = client_for(make_user(Role.influencer))
    assert other.get(f"/api/v1/influencers/{profile_id}/insights").status_code == 403
    owner = client_for(make_user(Role.business_owner))
    assert owner.get(f"/api/v1/influencers/{profile_id}/insights").status_code == 403
    admin = client_for(make_user(Role.admin))
    assert admin.get(f"/api/v1/influencers/{profile_id}/insights").status_code == 200


def test_admin_verification(client_for: ClientFor, make_user: MakeUser, db: Session) -> None:
    infl_user = make_user(Role.influencer)
    c = client_for(infl_user)
    pid = c.post("/api/v1/influencers/me", json=PROFILE).json()["id"]
    admin = client_for(make_user(Role.admin))

    def approve() -> Any:
        body = {"status": "verified", "review_key": seen(admin, pid)}
        return admin.post(f"/api/v1/admin/influencers/{pid}/verification", json=body)

    early = approve()
    assert early.status_code == 409 and early.json()["error"]["code"] == "missing_insights"

    c.put("/api/v1/influencers/me/audience", json=_audience(db))
    c.post("/api/v1/influencers/me/insights", files={"file": ("x.png", PNG_BYTES, "image/png")})
    queue = admin.get(
        "/api/v1/admin/influencers", params={"status": "pending", "submitted": True}
    ).json()
    assert [i["handle"] for i in queue["items"]] == ["foodieraj"]

    no_note = admin.post(
        f"/api/v1/admin/influencers/{pid}/verification", json={"status": "rejected"}
    )
    assert no_note.status_code == 422
    rejected = admin.post(
        f"/api/v1/admin/influencers/{pid}/verification",
        json={"status": "rejected", "note": "Screenshot is blurry"},
    )
    assert rejected.json()["verification_status"] == "rejected"
    # Re-uploading puts the profile back in the queue.
    c.post("/api/v1/influencers/me/insights", files={"file": ("x.png", PNG_BYTES, "image/png")})
    assert c.get("/api/v1/influencers/me").json()["verification_status"] == "pending"

    approved = approve()
    assert approved.status_code == 200
    detail = approved.json()
    assert detail["verification_status"] == "verified" and detail["user_email"] == infl_user.email

    types = list(
        db.scalars(
            select(Notification.type)
            .where(Notification.user_id == infl_user.id)
            .order_by(Notification.created_at)
        )
    )
    assert types == ["verification_rejected", "verification_approved"]
    actions = set(db.scalars(select(AuditLog.action)))
    assert {"influencer.rejected", "influencer.verified"} <= actions

    assert c.get("/api/v1/admin/influencers").status_code == 403
    assert (
        c.post(
            f"/api/v1/admin/influencers/{pid}/verification", json={"status": "verified"}
        ).status_code
        == 403
    )


def test_profile_update(client_for: ClientFor, make_user: MakeUser, db: Session) -> None:
    c = client_for(make_user(Role.influencer))
    c.post("/api/v1/influencers/me", json=PROFILE)
    res = c.patch(
        "/api/v1/influencers/me",
        json={"bio": "New bio", "follower_count": 30000, "home_city_id": str(city(db).id)},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["bio"] == "New bio" and body["home_city"]["name"] == "Hyderabad"
    assert db.scalar(select(InfluencerProfile.follower_count)) == 30000


def test_owner_cannot_use_influencer_endpoints(
    client: TestClient, client_for: ClientFor, make_user: MakeUser
) -> None:
    c = client_for(make_user(Role.business_owner))
    assert c.post("/api/v1/influencers/me", json=PROFILE).status_code == 403
    assert c.get("/api/v1/influencers/me").status_code == 403
