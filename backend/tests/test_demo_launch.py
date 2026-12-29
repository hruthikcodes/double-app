from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import cli
from app.models import InfluencerProfile, LaunchBooking, LaunchClick, User
from app.models.enums import Role
from app.services.demo_launch import BRAND_EMAIL, demo_png, seed_launch_demo
from tests.conftest import ClientFor, MakeUser


def _login(app: FastAPI, email: str, password: str) -> TestClient:
    c = TestClient(app)
    assert (
        c.post("/api/v1/auth/login", json={"email": email, "password": password}).status_code == 200
    )
    return c


def test_launch_demo_is_idempotent_and_bookable(
    app: FastAPI, db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    result = seed_launch_demo(db)
    assert result.created and result.activity is None
    roles = [login.role for login in result.logins]
    assert roles == ["business_owner"] + ["influencer"] * 10
    assert all(login.email.endswith("example.com") for login in result.logins)
    pages = db.scalars(select(InfluencerProfile)).all()
    assert len(pages) == 10 and all(p.ownership_verified_at for p in pages)
    assert sorted(len(p.portfolio) for p in pages if p.is_designer) == [4, 6]
    assert {p.account_type.value for p in pages} == {
        "meme_page",
        "movie_page",
        "college_page",
        "city_page",
        "designer",
    }
    assert not seed_launch_demo(db).created
    assert db.scalar(select(func.count()).select_from(User)) == 11

    # The PR lead can plan and get a recommendation priced from the demo pages' rates.
    owner = next(lg for lg in result.logins if lg.role == "business_owner")
    brand = _login(app, owner.email, owner.password)
    rec = brand.post(
        "/api/v1/launch/recommend",
        json={"budget_paise": 50_000_000, "industry": "movie", "languages": ["telugu"]},
    ).json()
    meme = next(line for line in rec["lines"] if line["account_type"] == "meme_page")
    assert meme["price_source"] == "rates" and meme["available_pages"] == 5


def test_launch_demo_with_activity(
    app: FastAPI, db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    result = seed_launch_demo(db, with_activity=True)
    assert result.activity and "Neelambari" in result.activity
    statuses = dict(
        db.execute(select(LaunchBooking.status, func.count()).group_by(LaunchBooking.status)).all()
    )
    assert {s.value for s in statuses} == {
        "completed",
        "verified",
        "published",
        "approved",
        "submitted",
        "offered",
        "declined",
    }
    assert db.scalar(select(func.count()).select_from(LaunchClick)) == 140 + 64 + 12

    owner = next(lg for lg in result.logins if lg.role == "business_owner")
    brand = _login(app, owner.email, owner.password)
    [campaign] = brand.get("/api/v1/launch/campaigns").json()["items"]
    assert campaign["status"] == "active"
    report = brand.get(f"/api/v1/launch/campaigns/{campaign['id']}/report").json()
    assert report["posts_published"] == 3 and report["valid_clicks"] == 216
    assert report["best_pages"][0]["page"]["handle"] == "golconda.giggles"
    assert [(d["page"]["handle"], d["used_by"]) for d in report["designs"]] == [
        ("punchline.pixels", 1)
    ]
    assert report["spend"]["earned_total_paise"] > 0

    detail = brand.get(f"/api/v1/launch/campaigns/{campaign['id']}").json()
    meme_line = next(line for line in detail["lines"] if line["account_type"] == "meme_page")
    assert meme_line["committed"] == 4
    review = next(
        b
        for b in brand.get(f"/api/v1/launch/campaigns/{campaign['id']}/bookings").json()
        if b["status"] == "submitted"
    )
    assert review["page"]["handle"] == "tolly.trailers.daily"
    booking = brand.get(f"/api/v1/launch/bookings/{review['id']}").json()
    media = brand.get(f"/api/v1/launch/submissions/{booking['submissions'][0]['id']}/media/0")
    assert media.status_code == 200 and media.content.startswith(b"\x89PNG")
    assert "Draft sent" in [t["action"] for t in booking["timeline"]]

    page = next(lg for lg in result.logins if lg.who == "Page @golconda.giggles")
    earnings = _login(app, page.email, page.password).get("/api/v1/launch/earnings").json()
    assert (earnings["earned_paise"], earnings["paid_paise"]) == (400_000, 400_000)

    ops = client_for(make_user(Role.admin))
    queue = ops.get("/api/v1/admin/launch/queue").json()
    assert [q["handle"] for q in queue["posts_to_verify"]] == ["vizag.vibes.memes"]
    assert queue["funding"][0]["funded_paise"] == 2_500_000


def test_demo_png_is_a_real_png() -> None:
    data = demo_png(8, 8)
    assert data.startswith(b"\x89PNG\r\n\x1a\n") and data.endswith(b"IEND\xaeB`\x82")


def test_cli_launch_logins_are_saved_separately(
    db: Session, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "logins.txt"
    assert cli.main(["demo", "--launch", "--logins-file", str(target)]) == 0
    assert "owner@cafemocha.example.com" in target.read_text()
    launch_file = tmp_path / "logins-launch.txt"
    assert BRAND_EMAIL in launch_file.read_text()
    assert cli.main(["demo", "--launch", "--logins-file", str(target)]) == 0
    assert "Launch demo already exists" in capsys.readouterr().out
