"""A ready-made "Café Mocha × @foodieraj" world for code and redemption tests."""

from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.models import Branch, Business, Campaign, Deal, InfluencerProfile, User
from app.models.enums import Role
from tests.conftest import MakeUser
from tests.factories import (
    assign_staff,
    make_business,
    make_campaign,
    make_deal,
    make_influencer,
)


@dataclass
class World:
    owner: User
    business: Business
    branch: Branch
    campaign: Campaign
    influencer_user: User
    influencer: InfluencerProfile
    deal: Deal
    staff: User

    @property
    def slug(self) -> str:
        assert self.deal.slug is not None
        return self.deal.slug


def offer_world(
    db: Session, make_user: MakeUser, *, commission_bps: int = 1200, **campaign: Any
) -> World:
    owner = make_user(Role.business_owner, full_name="Mona Owner")
    business, branch = make_business(db, owner)
    camp = make_campaign(db, business, [branch], owner, **campaign)
    influencer_user = make_user(Role.influencer, full_name="Raj")
    influencer = make_influencer(db, influencer_user, "foodieraj")
    deal = make_deal(
        db, camp, influencer, commission_bps=commission_bps, slug="cafe-mocha-x-foodieraj"
    )
    staff = assign_staff(db, make_user(Role.business_staff, full_name="Sam Cashier"), branch)
    return World(owner, business, branch, camp, influencer_user, influencer, deal, staff)
