"""Ownership helpers: owners see only their business, influencers only their deals."""

from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import AppError
from app.models import (
    Branch,
    BranchStaff,
    Business,
    Campaign,
    City,
    Deal,
    InfluencerProfile,
    Locality,
)
from app.models.enums import BusinessCategory, DealStatus, Platform, Role
from app.services import access
from tests.conftest import MakeUser


@pytest.fixture
def world(db: Session, make_user: MakeUser) -> dict:
    hyd = db.scalar(select(City).where(City.name == "Hyderabad"))
    loc = db.scalar(select(Locality).where(Locality.name == "Chandanagar"))
    assert hyd and loc
    owner_a, owner_b = make_user(Role.business_owner), make_user(Role.business_owner)
    staff_a = make_user(Role.business_staff)
    inf_a, inf_b = make_user(Role.influencer), make_user(Role.influencer)
    admin = make_user(Role.admin)
    biz_a = Business(owner_user_id=owner_a.id, name="A", category=BusinessCategory.cafe)
    biz_b = Business(owner_user_id=owner_b.id, name="B", category=BusinessCategory.cafe)
    db.add_all([biz_a, biz_b])
    db.flush()
    br_a = Branch(business_id=biz_a.id, name="A1", address="x", locality_id=loc.id)
    br_b = Branch(business_id=biz_b.id, name="B1", address="y", locality_id=loc.id)
    db.add_all([br_a, br_b])
    db.flush()
    db.add(BranchStaff(branch_id=br_a.id, user_id=staff_a.id))
    p_a = InfluencerProfile(
        user_id=inf_a.id, display_name="A", handle="inf_a", platform=Platform.instagram
    )
    p_b = InfluencerProfile(
        user_id=inf_b.id, display_name="B", handle="inf_b", platform=Platform.instagram
    )
    db.add_all([p_a, p_b])
    now = clock.now()
    camp = Campaign(
        business_id=biz_a.id,
        created_by_user_id=owner_a.id,
        title="T",
        offer_text="O",
        target_city_id=hyd.id,
        default_commission_bps=1000,
        budget_paise=500000,
        starts_at=now,
        ends_at=now + timedelta(days=30),
        branch_ids=[br_a.id],
    )
    db.add(camp)
    db.flush()
    deal = Deal(
        campaign_id=camp.id,
        influencer_id=p_a.id,
        commission_bps=1000,
        status=DealStatus.proposed,
    )
    db.add(deal)
    db.commit()
    return locals()


def _denied(fn: object, *args: object) -> int:
    with pytest.raises(AppError) as exc:
        fn(*args)  # type: ignore[operator]
    return exc.value.status_code


def test_business_ownership(db: Session, world: dict) -> None:
    w = world
    assert access.business_for(db, w["owner_a"], w["biz_a"].id).id == w["biz_a"].id
    assert access.business_for(db, w["admin"], w["biz_b"].id).id == w["biz_b"].id
    assert _denied(access.business_for, db, w["owner_a"], w["biz_b"].id) == 403
    assert _denied(access.business_for, db, w["staff_a"], w["biz_a"].id) == 403
    assert _denied(access.business_for, db, w["inf_a"], w["biz_a"].id) == 403
    assert _denied(access.branch_for, db, w["owner_b"], w["br_a"].id) == 403


def test_redeem_branches(db: Session, world: dict) -> None:
    w = world
    assert access.redeemable_branch_ids(db, w["staff_a"]) == {w["br_a"].id}
    assert access.redeemable_branch_ids(db, w["owner_b"]) == {w["br_b"].id}
    assert access.redeemable_branch_ids(db, w["admin"]) is None
    assert access.redeemable_branch_ids(db, w["inf_a"]) == set()
    assert access.assert_can_redeem_at(db, w["staff_a"], w["br_a"].id).id == w["br_a"].id
    assert _denied(access.assert_can_redeem_at, db, w["staff_a"], w["br_b"].id) == 403


def test_campaign_and_deal_ownership(db: Session, world: dict) -> None:
    w = world
    assert access.campaign_for(db, w["owner_a"], w["camp"].id)
    assert _denied(access.campaign_for, db, w["owner_b"], w["camp"].id) == 403
    assert _denied(access.campaign_for, db, w["staff_a"], w["camp"].id) == 403
    assert access.deal_for(db, w["inf_a"], w["deal"].id)
    assert access.deal_for(db, w["owner_a"], w["deal"].id)
    assert _denied(access.deal_for, db, w["inf_b"], w["deal"].id) == 403
    assert _denied(access.deal_for, db, w["owner_b"], w["deal"].id) == 403
    assert _denied(access.deal_for, db, w["staff_a"], w["deal"].id) == 403


def test_missing_things_are_404(db: Session, world: dict) -> None:
    import uuid

    assert _denied(access.business_for, db, world["admin"], uuid.uuid4()) == 404
    assert _denied(access.deal_for, db, world["admin"], uuid.uuid4()) == 404
    assert _denied(access.my_business, db, world["inf_a"]) == 404
