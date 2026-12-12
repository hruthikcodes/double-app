import os
import stat
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import cli
from app.core import clock
from app.models import Business, InfluencerProfile, OfferCode, Redemption, User
from app.models.enums import RedemptionStatus, Role, VerificationStatus
from app.services.demo import seed_demo


def test_demo_dataset(db: Session) -> None:
    result = seed_demo(db)
    assert result.created and result.activity is None
    roles = sorted(login.role for login in result.logins)
    assert roles == ["admin", "business_owner", "business_staff"] + ["influencer"] * 5
    assert all(len(login.password) >= 12 for login in result.logins)
    assert all(login.email.endswith("example.com") for login in result.logins)
    verified = db.scalar(
        select(func.count())
        .select_from(InfluencerProfile)
        .where(InfluencerProfile.verification_status == VerificationStatus.verified)
    )
    assert verified == 5
    business = db.scalar(select(Business).where(Business.name == "Café Mocha"))
    assert business is not None and business.branches[0].locality.name == "Chandanagar"
    # Idempotent: a second run creates nothing and reveals no passwords.
    again = seed_demo(db)
    assert not again.created and again.logins == []
    assert db.scalar(select(func.count()).select_from(User)) == 8


def test_demo_matches_rank_foodieraj_first(db: Session, app) -> None:
    result = seed_demo(db)
    owner = next(lg for lg in result.logins if lg.role == Role.business_owner.value)
    client = TestClient(app)
    r = client.post("/api/v1/auth/login", json={"email": owner.email, "password": owner.password})
    assert r.status_code == 200, r.text
    branch_id = client.get("/api/v1/businesses/me").json()["branches"][0]["id"]
    from tests.factories import campaign_payload

    r = client.post("/api/v1/campaigns", json=campaign_payload(db, [branch_id], launch=True))
    assert r.status_code == 201, r.text
    matches = client.get(f"/api/v1/campaigns/{r.json()['id']}/matches").json()
    assert matches[0]["handle"] == "foodieraj"


def test_demo_with_activity(db: Session, app) -> None:
    result = seed_demo(db, with_activity=True)
    assert result.activity and "/o/cafe-mocha-x-foodieraj" in result.activity
    counts = dict(
        db.execute(select(Redemption.status, func.count()).group_by(Redemption.status)).all()
    )
    assert counts[RedemptionStatus.verified] == 20
    assert counts[RedemptionStatus.flagged] == 1
    # Nothing is dated in the future, whatever the time of day the demo is created.
    latest = db.scalar(select(func.max(Redemption.created_at)))
    assert latest is not None and latest <= clock.now()
    assert db.scalar(select(func.max(OfferCode.issued_at))) <= clock.now()
    fees = db.scalar(
        select(func.sum(Redemption.double_fee_paise)).where(
            Redemption.status == RedemptionStatus.verified
        )
    )
    assert fees == 20 * 3000
    owner = next(lg for lg in result.logins if lg.role == "business_owner")
    client = TestClient(app)
    client.post("/api/v1/auth/login", json={"email": owner.email, "password": owner.password})
    totals = client.get("/api/v1/reports/business").json()["totals"]
    assert totals["verified_bills"] == 20 and totals["refunded"] == 1


def test_cli_saves_logins_privately(
    db: Session, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "logins.txt"
    assert cli.main(["demo", "--logins-file", str(target)]) == 0
    if os.name == "posix":  # Windows has no POSIX permission bits
        assert stat.S_IMODE(target.stat().st_mode) == 0o600
    assert "owner@cafemocha.example.com" in target.read_text()
    assert "Saved to" in capsys.readouterr().out
    # Inside the repository is refused.
    inside = Path(cli.REPO_ROOT) / "logins.txt"
    assert cli.main(["demo", "--logins-file", str(inside)]) == 1
    assert not inside.exists()
