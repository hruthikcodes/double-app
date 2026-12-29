from datetime import timedelta

import pytest
from sqlalchemy.orm import Session

from app.core import clock
from app.models import OfferCode, Redemption
from app.models.enums import CodeStatus, DealStatus, PricingPlan, RedemptionStatus, Role
from app.services.matching import age_label
from tests.conftest import ClientFor, MakeUser
from tests.factories import make_business, make_campaign, make_deal, make_influencer


@pytest.mark.parametrize(
    ("brackets", "label"),
    [
        (["18-24", "25-34"], "18–34"),
        (["25-34", "18-24"], "18–34"),
        (["35-44", "45+"], "35+"),
        (["13-17", "25-34"], "13–17 and 25–34"),
        (["18-24"], "18–24"),
        ([], ""),
    ],
)
def test_age_label(brackets: list[str], label: str) -> None:
    assert age_label(brackets) == label


def _seed(db: Session, make_user: MakeUser) -> dict[str, object]:
    owner = make_user(Role.business_owner)
    business, branch = make_business(db, owner)
    campaign = make_campaign(db, business, [branch], owner)
    people = {
        "foodieraj": make_influencer(
            db,
            make_user(Role.influencer),
            "foodieraj",
            follower_count=42000,
            cities={"Hyderabad": 7000},
            localities={"Chandanagar": 2500, "Miyapur": 800},
            ages={"18-24": 4500, "25-34": 3000, "35-44": 1500},
        ),
        "hydfoodie": make_influencer(
            db,
            make_user(Role.influencer),
            "hydfoodie",
            follower_count=90000,
            cities={"Hyderabad": 7500},
            localities={"Chandanagar": 900, "Miyapur": 1500, "Kukatpally": 2000},
            ages={"18-24": 3000, "25-34": 3500},
        ),
        "lifestyleluv": make_influencer(
            db,
            make_user(Role.influencer),
            "lifestyleluv",
            niches=("lifestyle", "fashion"),
            follower_count=15000,
            cities={"Hyderabad": 6000},
            localities={"Chandanagar": 1200},
        ),
        "pune_eats": make_influencer(
            db,
            make_user(Role.influencer),
            "pune_eats",
            follower_count=60000,
            cities={"Pune": 8000},
            localities={},
        ),
    }
    # Not eligible: pending verification, or a deactivated account.
    make_influencer(
        db,
        make_user(Role.influencer),
        "pendingpal",
        localities={"Chandanagar": 9000},
        verified=False,
    )
    make_influencer(
        db,
        make_user(Role.influencer, is_active=False),
        "gonegirl",
        localities={"Chandanagar": 9000},
    )
    return {"owner": owner, "business": business, "branch": branch, "campaign": campaign, **people}


def test_ranking_and_explanations(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    s = _seed(db, make_user)
    c = client_for(s["owner"])  # type: ignore[arg-type]
    r = c.get(f"/api/v1/campaigns/{s['campaign'].id}/matches")  # type: ignore[attr-defined]
    assert r.status_code == 200, r.text
    results = r.json()
    assert [m["handle"] for m in results] == ["foodieraj", "hydfoodie", "lifestyleluv", "pune_eats"]

    top = results[0]
    assert top["explanation"] == (
        "25% of followers in Chandanagar, 8% in Miyapur · 70% in Hyderabad · "
        "75% aged 18–34 · food · new to NextBanyan"
    )
    assert top["breakdown"] == {
        "locality": 13.2,
        "city": 10.5,
        "age": 18.75,
        "niche": 10.0,
        "performance": 0.0,
    }
    assert top["score"] == pytest.approx(52.45, abs=0.06)
    assert top["locality_share_bps"] == 3300
    assert top["existing_deal"] is None

    lifestyle = results[2]
    assert lifestyle["breakdown"]["niche"] == 0
    assert "different topics" in lifestyle["explanation"]
    pune = results[3]
    assert pune["explanation"].startswith(
        "No followers listed in your target areas · None listed in Hyderabad"
    )
    for m in results:
        assert 0 <= m["score"] <= 100


def test_filters(db: Session, make_user: MakeUser, client_for: ClientFor) -> None:
    s = _seed(db, make_user)
    c = client_for(s["owner"])  # type: ignore[arg-type]
    url = f"/api/v1/campaigns/{s['campaign'].id}/matches"  # type: ignore[attr-defined]

    assert [m["handle"] for m in c.get(url, params={"niche": "lifestyle"}).json()] == [
        "lifestyleluv"
    ]
    handles = [m["handle"] for m in c.get(url, params={"min_followers": 50000}).json()]
    assert handles == ["hydfoodie", "pune_eats"]
    assert c.get(url, params={"has_past_campaigns": "true"}).json() == []
    assert c.get(url, params={"niche": "astrology"}).status_code == 422


def test_past_performance_and_existing_deals(
    db: Session, make_user: MakeUser, client_for: ClientFor
) -> None:
    s = _seed(db, make_user)
    owner, business, branch = s["owner"], s["business"], s["branch"]
    hyd = s["hydfoodie"]
    # A finished earlier campaign: 20 codes, 10 verified bills (+1 refunded, which doesn't count).
    old = make_campaign(db, business, [branch], owner, title="Old")  # type: ignore[arg-type]
    old_deal = make_deal(db, old, hyd, status=DealStatus.ended)  # type: ignore[arg-type]
    now = clock.now()
    for n in range(20):
        code = OfferCode(
            deal_id=old_deal.id,
            code=f"NXB-T{n:05d}",
            status=CodeStatus.redeemed if n < 11 else CodeStatus.expired,
            issued_at=now - timedelta(days=9),
            expires_at=now - timedelta(days=6),
        )
        db.add(code)
        db.flush()
        if n < 11:
            db.add(
                Redemption(
                    code_id=code.id,
                    deal_id=old_deal.id,
                    campaign_id=old.id,
                    branch_id=branch.id,  # type: ignore[attr-defined]
                    redeemed_by_user_id=owner.id,  # type: ignore[attr-defined]
                    bill_number=f"B-{n}",
                    bill_amount_paise=60000,
                    commission_bps=1000,
                    commission_paise=6000,
                    double_fee_paise=3000,
                    pricing_plan=PricingPlan.per_bill,
                    status=RedemptionStatus.verified if n < 10 else RedemptionStatus.refunded,
                )
            )
    db.commit()
    # Invite foodieraj to the current campaign.
    campaign = s["campaign"]
    make_deal(db, campaign, s["foodieraj"], status=DealStatus.proposed)  # type: ignore[arg-type]

    c = client_for(owner)  # type: ignore[arg-type]
    results = c.get(f"/api/v1/campaigns/{campaign.id}/matches").json()  # type: ignore[attr-defined]
    by_handle = {m["handle"]: m for m in results}
    h = by_handle["hydfoodie"]
    assert (h["past_campaigns"], h["verified_bills"]) == (1, 10)
    # 0.5 * 10/100 volume + 0.5 * 10/20 conversion = 0.3 → 3 points.
    assert h["breakdown"]["performance"] == pytest.approx(3.0)
    assert h["explanation"].endswith("food · 1 past campaign, 10 verified bills")
    assert by_handle["foodieraj"]["existing_deal"]["status"] == "proposed"

    past_only = c.get(
        f"/api/v1/campaigns/{campaign.id}/matches",  # type: ignore[attr-defined]
        params={"has_past_campaigns": "true"},
    ).json()
    assert [m["handle"] for m in past_only] == ["hydfoodie"]
    new_only = c.get(
        f"/api/v1/campaigns/{campaign.id}/matches",  # type: ignore[attr-defined]
        params={"has_past_campaigns": "false"},
    ).json()
    assert "hydfoodie" not in [m["handle"] for m in new_only]
