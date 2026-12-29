"""Creator ecosystem (LocalPulse brief §1): page types, languages, rates, reach and the bio-code
ownership check."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, InfluencerProfile, Notification
from app.models.enums import Role, VerificationStatus
from tests.conftest import ClientFor, MakeUser
from tests.factories import make_influencer, seen

MEME_PAGE = {
    "display_name": "Hyderabad Memes",
    "handle": "hyd.memes",
    "platform": "instagram",
    "niches": ["comedy", "movies"],
    "follower_count": 180000,
    "account_type": "meme_page",
    "languages": ["telugu", "english", "telugu"],
    "content_rating": "family",
    "median_reach": 52000,
    "avg_shares": 1400,
    "rate_post_paise": 300000,
    "rate_story_paise": 120000,
    "payout_upi": "  HydMemes@OKAXIS ",
}


def test_page_owner_registers_with_rates_and_gets_a_bio_code(
    client_for: ClientFor, make_user: MakeUser
) -> None:
    c = client_for(make_user(Role.influencer))
    res = c.post("/api/v1/influencers/me", json=MEME_PAGE)
    assert res.status_code == 201, res.text
    p = res.json()
    assert (p["account_type"], p["content_rating"]) == ("meme_page", "family")
    assert p["languages"] == ["telugu", "english"]  # de-duplicated, order kept
    assert (p["median_reach"], p["avg_shares"]) == (52000, 1400)
    assert (p["rate_post_paise"], p["rate_story_paise"], p["rate_reel_paise"]) == (
        300000,
        120000,
        None,
    )
    assert p["payout_upi"] == "hydmemes@okaxis"
    assert p["ownership_code"].startswith("BANYAN-") and len(p["ownership_code"]) == 13
    assert p["ownership_verified_at"] is None
    me = c.get("/api/v1/auth/me").json()["influencer"]
    assert me["account_type"] == "meme_page"

    # Personal influencers stay the default for existing sign-up flows.
    other = client_for(make_user(Role.influencer))
    body = {k: v for k, v in MEME_PAGE.items() if k not in {"account_type", "payout_upi"}}
    res = other.post("/api/v1/influencers/me", json=body | {"handle": "raj.eats"})
    assert res.json()["account_type"] == "influencer"
    assert res.json()["ownership_code"] != p["ownership_code"]


def test_creator_field_validation(client_for: ClientFor, make_user: MakeUser) -> None:
    c = client_for(make_user(Role.influencer))
    for bad in (
        {"payout_upi": "not-a-upi"},
        {"account_type": "podcast"},
        {"languages": ["klingon"]},
        {"content_rating": "spicy"},
        {"median_reach": -1},
        {"rate_post_paise": -100},
        {"languages": ["telugu", "hindi", "english", "tamil", "kannada", "urdu"]},
    ):
        res = c.post("/api/v1/influencers/me", json=MEME_PAGE | bad)
        assert res.status_code == 422, bad


def test_admin_confirms_ownership(client_for: ClientFor, make_user: MakeUser, db: Session) -> None:
    admin = make_user(Role.admin)
    inf_user = make_user(Role.influencer)
    page = make_influencer(db, inf_user, "hyd.memes")
    assert page.ownership_code is None  # factory rows predate codes; the admin action adds one

    # Only admins can decide.
    url = f"/api/v1/admin/influencers/{page.id}/ownership"
    assert client_for(inf_user).post(url, json={"verified": True}).status_code == 403
    assert (
        client_for(make_user(Role.business_owner)).post(url, json={"verified": True}).status_code
        == 403
    )

    ops = client_for(admin)
    res = ops.post(url, json={"verified": True, "review_key": seen(ops, page.id)})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["ownership_verified_at"] is not None
    assert body["ownership_code"].startswith("BANYAN-")
    note = db.scalar(select(Notification).where(Notification.user_id == inf_user.id))
    assert note is not None and note.type == "ownership_verified"
    actions = set(db.scalars(select(AuditLog.action).where(AuditLog.entity_id == str(page.id))))
    assert "influencer.ownership_verified" in actions

    listing = client_for(admin).get("/api/v1/admin/influencers").json()["items"]
    assert listing[0]["ownership_verified"] is True and listing[0]["account_type"] == "influencer"

    # Clearing it works too (e.g. the code was on someone else's page).
    res = client_for(admin).post(url, json={"verified": False})
    assert res.json()["ownership_verified_at"] is None
    assert "influencer.ownership_cleared" in set(
        db.scalars(select(AuditLog.action).where(AuditLog.entity_id == str(page.id)))
    )


def test_handle_change_needs_a_new_ownership_check(
    client_for: ClientFor, make_user: MakeUser, db: Session
) -> None:
    admin = make_user(Role.admin)
    inf_user = make_user(Role.influencer)
    c = client_for(inf_user)
    pid = c.post("/api/v1/influencers/me", json=MEME_PAGE).json()["id"]
    ops = client_for(admin)
    confirm = {"verified": True, "review_key": seen(ops, pid)}
    ops.post(f"/api/v1/admin/influencers/{pid}/ownership", json=confirm)

    res = c.patch("/api/v1/influencers/me", json={"rate_post_paise": 350000})
    assert res.json()["ownership_verified_at"] is not None  # unrelated edits keep it

    res = c.patch("/api/v1/influencers/me", json={"handle": "hyd.memes.official"})
    assert res.status_code == 200, res.text
    assert res.json()["ownership_verified_at"] is None
    assert "influencer.ownership_reset" in set(
        db.scalars(select(AuditLog.action).where(AuditLog.entity_id == pid))
    )


def test_account_type_change_sends_verified_page_back_to_queue(
    client_for: ClientFor, make_user: MakeUser, db: Session
) -> None:
    admin = make_user(Role.admin)
    inf_user = make_user(Role.influencer)
    page = make_influencer(db, inf_user, "hyd.memes")
    c = client_for(inf_user)

    res = c.patch(
        "/api/v1/influencers/me",
        json={"languages": ["telugu"], "content_rating": "mature"},
    )
    assert res.json()["verification_status"] == "verified"

    res = c.patch("/api/v1/influencers/me", json={"account_type": "meme_page"})
    assert res.status_code == 200, res.text
    assert res.json()["verification_status"] == "pending"
    db.refresh(page)
    assert page.verification_status == VerificationStatus.pending
    note = db.scalar(select(Notification).where(Notification.user_id == admin.id))
    assert note is not None and "account type" in note.title


def test_public_profile_shows_page_type_and_languages(
    client_for: ClientFor, make_user: MakeUser, db: Session
) -> None:
    page = make_influencer(db, make_user(Role.influencer), "hyd.memes")
    page.languages = ["telugu"]
    db.commit()
    res = client_for(None).get("/api/v1/public/influencers/hyd.memes")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["account_type"] == "influencer" and body["languages"] == ["telugu"]
    assert "payout_upi" not in body and "rate_post_paise" not in body  # private to the creator


def test_brands_and_agencies_can_sign_up(client_for: ClientFor, make_user: MakeUser) -> None:
    c = client_for(make_user(Role.business_owner))
    res = c.post("/api/v1/businesses", json={"name": "Sunrise Pictures", "category": "film"})
    assert res.status_code == 201, res.text
    assert res.json()["category"] == "film"
    me = c.get("/api/v1/auth/me").json()["business"]
    assert me["category"] == "film" and me["branch_count"] == 0


def test_existing_profiles_default_to_influencer(db: Session, make_user: MakeUser) -> None:
    page = make_influencer(db, make_user(Role.influencer), "old.timer")
    stored = db.scalar(select(InfluencerProfile).where(InfluencerProfile.id == page.id))
    assert stored is not None
    assert (stored.account_type.value, stored.content_rating.value, stored.languages) == (
        "influencer",
        "general",
        [],
    )
