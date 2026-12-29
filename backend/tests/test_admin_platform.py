"""How the platform is doing, whether the server is healthy, and the places people choose from."""

import os
import time
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.config import get_settings
from app.data.geo import CITIES
from app.jobs import verify
from app.models import City, JobRun, Locality, Notification
from app.models.enums import RedemptionStatus, Role
from app.services import insights, system
from app.services.seed import seed_reference_data
from tests.conftest import ClientFor, MakeUser
from tests.factories import city, locality, make_code, make_redemption
from tests.scenario import offer_world

ADMIN = "/api/v1/admin"


def _error(res: Any) -> tuple[int, str]:
    return res.status_code, res.json()["error"]["code"]


@pytest.fixture
def ops(make_user: MakeUser, client_for: ClientFor) -> TestClient:
    return client_for(make_user(Role.admin, full_name="Asha"))


@pytest.mark.parametrize("role", [r for r in Role if r != Role.admin])
def test_only_admins(db: Session, make_user: MakeUser, client_for: ClientFor, role: Role) -> None:
    client = client_for(make_user(role))
    hyd = f"{ADMIN}/cities/{city(db).id}"
    for path in (f"{ADMIN}/insights", f"{ADMIN}/system", f"{ADMIN}/cities", f"{hyd}/areas"):
        assert client.get(path).status_code == 403
    body = {"name": "New Place", "state": "Goa"}
    for call in (
        client.post(f"{ADMIN}/cities", json=body),
        client.patch(hyd, json=body),
        client.delete(hyd),
        client.post(f"{hyd}/areas", json=body),
        client.patch(f"{ADMIN}/areas/{locality(db, 'Kondapur').id}", json=body),
        client.delete(f"{ADMIN}/areas/{locality(db, 'Kondapur').id}"),
    ):
        assert call.status_code == 403


# ---- numbers ---------------------------------------------------------------------------------


def test_numbers_compare_with_the_days_before(
    db: Session, make_user: MakeUser, client_for: ClientFor, ops: TestClient
) -> None:
    w = offer_world(db, make_user)
    now = clock.now()
    for days_ago, paise in ((0, 60_000), (2, 40_000), (8, 50_000)):
        at = now - timedelta(days=days_ago)
        make_redemption(
            db,
            w.deal,
            w.branch,
            w.staff,
            bill_paise=paise,
            status=RedemptionStatus.verified,
            created_at=at,
            double_fee_paise=3000,
        )
    make_redemption(db, w.deal, w.branch, w.staff, bill_paise=99_000)  # not verified yet
    make_code(db, w.deal)
    client_for(w.staff).patch("/api/v1/auth/me", json={"phone": "9876543210"})

    data = ops.get(f"{ADMIN}/insights", params={"days": 7}).json()
    figures = {f["key"]: f for f in data["figures"]}
    today = clock.to_ist(now).date()
    assert (data["bucket"], data["start"], data["end"]) == (
        "day",
        str(today - timedelta(days=6)),
        str(today),
    )
    assert len(data["buckets"]) == 7
    assert figures["sales"]["series"] == [0, 0, 0, 0, 40_000, 0, 60_000]
    assert (figures["sales"]["now"], figures["sales"]["before"]) == (100_000, 50_000)
    assert (figures["bills"]["now"], figures["fees"]["now"]) == (2, 6000)
    assert (figures["codes"]["now"], figures["codes"]["before"]) == (4, 1)
    assert figures["signups"]["now"] == 3  # the team doesn't count
    assert (figures["active"]["now"], figures["active"]["series"][-1]) == (1, 1)
    assert [(b["name"], b["count"], b["paise"]) for b in data["top_businesses"]] == [
        ("Café Mocha", 2, 100_000)
    ]
    assert [c["name"] for c in data["top_creators"]] == ["@foodieraj"]
    assert data["top_pages"] == []

    use = {f["key"]: f for f in data["features"]}
    assert (use["codes"]["now"], use["codes"]["before"]) == (4, 1)
    assert use["codes"]["last_used_at"] is not None
    assert (use["online"]["now"], use["online"]["last_used_at"]) == (0, None)
    assert ops.get(f"{ADMIN}/insights", params={"days": 0}).status_code == 422


def test_longer_periods_use_weeks_and_months() -> None:
    weeks = insights._buckets(date(2026, 12, 1), date(2026, 12, 29), "week")
    assert weeks == [date(2026, 11, 30) + timedelta(weeks=n) for n in range(5)]
    months = insights._buckets(date(2026, 10, 15), date(2026, 12, 29), "month")
    assert months == [date(2026, 10, 1), date(2026, 11, 1), date(2026, 12, 1)]
    assert [insights._bucket_of(d) for d in (7, 30, 90, 365)] == ["day", "day", "week", "month"]


def test_weeks_add_up(db: Session, make_user: MakeUser, ops: TestClient) -> None:
    w = offer_world(db, make_user)
    for days_ago in (0, 20, 55, 80):
        make_code(db, w.deal, issued_at=clock.now() - timedelta(days=days_ago))
    for days in (30, 90, 365):
        data = ops.get(f"{ADMIN}/insights", params={"days": days}).json()
        [codes] = [f for f in data["figures"] if f["key"] == "codes"]
        assert sum(codes["series"]) == codes["now"], days
        assert len(codes["series"]) == len(data["buckets"])


def test_every_feature_counts_real_actions() -> None:
    from app.services.activity import TEXT

    actions = {key.partition("=")[0] for key in TEXT}
    for _, label, prefixes in insights.FEATURES:
        for prefix in prefixes:
            ends_open = prefix.endswith((".", "_"))
            assert any(a.startswith(prefix) if ends_open else a == prefix for a in actions), label


# ---- the server ------------------------------------------------------------------------------


@pytest.fixture
def backups(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    monkeypatch.setattr(get_settings(), "backup_dir", tmp_path)
    yield tmp_path


def _backup(folder: Path, hours_ago: float) -> datetime:
    file = folder / f"double-{hours_ago}.dump"
    file.write_bytes(b"x" * 1000)
    at = time.time() - hours_ago * 3600
    os.utime(file, (at, at))
    return clock.to_ist(datetime.fromtimestamp(at, UTC))


def test_a_healthy_server(db: Session, ops: TestClient, backups: Path) -> None:
    _backup(backups, 50)
    _backup(backups, 3)
    (backups / "uploads-1.tar.gz").write_bytes(b"x")
    assert verify.main([]) == 0
    res = ops.get(f"{ADMIN}/system")
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["problems"] == []
    assert data["job"]["finished_at"] and data["job"]["error"] is None
    assert data["job"]["result"]["verified"] == 0
    assert (data["backup"]["kept"], data["backup"]["size_bytes"]) == (2, 1000)
    assert 0 < data["disk_free_bytes"] < data["disk_total_bytes"]
    assert data["database_bytes"] > 0


def test_without_a_backup_folder(ops: TestClient, backups: Path) -> None:
    assert ops.get(f"{ADMIN}/system").json()["problems"] == ["There's no backup yet."]
    backups.rmdir()
    data = ops.get(f"{ADMIN}/system").json()
    assert (data["backup"], data["problems"]) == (None, [])  # we can't tell


def test_problems_are_told_once_a_day(
    db: Session, make_user: MakeUser, client_for: ClientFor, backups: Path
) -> None:
    asha = make_user(Role.admin)
    make_user(Role.influencer)  # isn't told
    day = _backup(backups, 30)
    problem = f"The last backup is from {day.day} {day:%B %Y}."
    for _ in range(3):  # it gets older every hour, but it's still the same problem
        verify.main([])
        clock.advance(timedelta(hours=1))
    [note] = db.scalars(select(Notification)).all()
    assert (note.type, note.title) == ("system_problem", problem)
    clock.advance(timedelta(days=1))
    verify.main([])
    assert db.scalars(select(Notification.title)).all() == [problem, problem]
    assert client_for(asha).get(f"{ADMIN}/overview").json()["problems"] == [problem]


def test_a_job_that_stops(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    assert system.problems(db) == []  # a new server hasn't run it yet
    verify.main([])
    clock.advance(timedelta(hours=5))
    [late] = system.problems(db)
    assert late.startswith("The hourly job hasn't run for 5 hours.")
    assert system.problems(db, by_the_job=True) == []

    def broken(*_: Any) -> None:
        raise RuntimeError("no such thing")

    monkeypatch.setattr(verify, "run_verification", broken)
    with pytest.raises(RuntimeError):
        verify.main([])
    db.expire_all()
    run = db.scalars(select(JobRun).order_by(JobRun.created_at.desc())).first()
    assert run is not None and run.error == "RuntimeError: no such thing"
    failed = ["The last hourly job didn't get done. The next one tries again."]
    assert system.problems(db) == failed

    clock.advance(timedelta(hours=1))
    system.job_started(db)  # and this one is killed halfway
    assert system.problems(db) == []
    clock.advance(timedelta(hours=1))
    assert system.problems(db) == failed
    assert system.health(db).job.error == "It was stopped before it was done."


def test_old_runs_are_dropped(db: Session) -> None:
    verify.main([])
    clock.advance(timedelta(days=31))
    verify.main([])
    assert db.scalar(select(func.count()).select_from(JobRun)) == 1


# ---- places ----------------------------------------------------------------------------------


@pytest.fixture
def places(db: Session) -> Iterator[None]:
    """Places are kept between tests, so put them back as they were."""
    before = {c.id for c in db.scalars(select(City))} | {a.id for a in db.scalars(select(Locality))}
    yield
    db.rollback()
    db.execute(delete(Locality).where(Locality.id.not_in(before)))
    db.execute(delete(City).where(City.id.not_in(before)))
    db.commit()


@pytest.mark.usefixtures("places")
def test_adding_places(db: Session, ops: TestClient, client: TestClient) -> None:
    res = ops.post(f"{ADMIN}/cities", json={"name": "  Nal   Gonda ", "state": "Telangana"})
    assert res.status_code == 201, res.text
    assert res.json()["name"] == "Nal Gonda"
    url = f"{ADMIN}/cities/{res.json()['id']}"
    twin = {"name": "nal gonda", "state": "telangana"}
    assert _error(ops.post(f"{ADMIN}/cities", json=twin)) == (409, "place_exists")
    assert ops.post(f"{ADMIN}/cities", json={"name": "K", "state": "Goa"}).status_code == 422
    elsewhere = {"name": "Nal Gonda", "state": "Goa"}
    assert ops.post(f"{ADMIN}/cities", json=elsewhere).status_code == 201

    area = ops.post(f"{url}/areas", json={"name": "Clock Tower"})
    assert area.status_code == 201, area.text
    assert _error(ops.post(f"{url}/areas", json={"name": "CLOCK TOWER"})) == (409, "place_exists")
    # Everyone can choose them now.
    assert "Nal Gonda" in [c["name"] for c in client.get("/api/v1/geo/cities").json()]
    assert [a["name"] for a in ops.get(f"{url}/areas").json()] == ["Clock Tower"]

    assert ops.patch(url, json={"name": "Nalgonda Town", "state": "Telangana"}).status_code == 200
    area_url = f"{ADMIN}/areas/{area.json()['id']}"
    assert ops.patch(area_url, json={"name": "Clock Tower Road"}).status_code == 200
    said = [e["text"] for e in ops.get(f"{ADMIN}/activity").json()["items"]]
    assert said[0] == "renamed Clock Tower, Nalgonda Town to Clock Tower Road, Nalgonda Town"
    assert said[1] == "renamed Nal Gonda, Telangana to Nalgonda Town, Telangana"
    assert said[2] == "added Clock Tower, Nal Gonda to the places people can choose"

    assert _error(ops.delete(url)) == (409, "place_in_use")  # it still has an area
    assert ops.delete(area_url).status_code == 204
    assert ops.delete(url).status_code == 204
    assert ops.delete(url).status_code == 404


def test_used_places_stay(db: Session, make_user: MakeUser, ops: TestClient) -> None:
    w = offer_world(db, make_user)
    [hyd] = [c for c in ops.get(f"{ADMIN}/cities").json() if c["name"] == "Hyderabad"]
    assert (hyd["branches"], hyd["areas"]) == (1, 20)
    rows = {a["name"]: a for a in ops.get(f"{ADMIN}/cities/{hyd['id']}/areas").json()}
    area = w.branch.locality.name
    assert rows[area]["branches"] == 1
    assert _error(ops.delete(f"{ADMIN}/areas/{rows[area]['id']}")) == (409, "place_in_use")
    # A campaign keeps the areas it aims at in a list.
    free = locality(db, "Kondapur")
    w.campaign.target_locality_ids = [free.id]
    db.commit()
    assert _error(ops.delete(f"{ADMIN}/areas/{free.id}")) == (409, "place_in_use")
    taken = {"name": area}
    assert _error(ops.patch(f"{ADMIN}/areas/{free.id}", json=taken)) == (409, "place_exists")


def test_a_deploy_doesnt_bring_back_removed_places(db: Session, ops: TestClient) -> None:
    name, state = CITIES[-1]
    gone = city(db, name)
    assert ops.delete(f"{ADMIN}/cities/{gone.id}").status_code == 204
    try:
        assert seed_reference_data(db).cities == 0
        assert db.scalar(select(City.id).where(City.name == name)) is None
    finally:
        db.add(City(name=name, state=state))
        db.commit()
