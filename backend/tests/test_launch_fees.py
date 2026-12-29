"""Launch Campaign money and rules, checked against the LocalPulse brief's own numbers."""

import pytest

from app.core.launch_matching_config import (
    LaunchSignals,
    engagement_score,
    price_score,
    reach_score,
    score,
    track_score,
)
from app.models.enums import BonusMetric
from app.services.launch_bookings import has_disclosure
from app.services.launch_fees import (
    PlanLine,
    charge_for,
    creator_budget,
    fee_for,
    plan_totals,
    rupees,
)
from app.services.launch_templates import TEMPLATES, bonus_condition, bonus_for_base


def test_demo_plan_matches_the_brief() -> None:
    # §3: 10 meme pages × ₹3,500 base, bonuses up to ₹500 each, NextBanyan fee 20% of cap → ₹50,000.
    t = plan_totals([PlanLine(10, 350_000, 50_000)], 2000)
    assert (t.pages, t.base_paise, t.bonus_paise) == (10, 3_500_000, 500_000)
    assert (t.fee_paise, t.total_paise) == (1_000_000, 5_000_000)


def test_movie_plan_matches_the_brief() -> None:
    # §2: 80 pages, ₹3,80,000 base, ₹20,000 bonuses, ₹1,00,000 NextBanyan fee = ₹5,00,000.
    lines = [
        PlanLine(40, 500_000, 25_000),  # Telugu meme pages: ₹2,00,000
        PlanLine(15, 600_000, 25_000),  # movie pages: ₹90,000
        PlanLine(15, 300_000, 25_000),  # college pages: ₹45,000
        PlanLine(10, 450_000, 25_000),  # city pages: ₹45,000
    ]
    t = plan_totals(lines, 2000)
    assert t.pages == 80
    assert (t.base_paise, t.bonus_paise) == (38_000_000, 2_000_000)
    assert (t.fee_paise, t.total_paise) == (10_000_000, 50_000_000)
    assert rupees(t.total_paise) == "₹5,00,000"


def test_meme_marketplace_split_matches_the_brief() -> None:
    # §7③: designer ₹500 + page ₹2,500 = ₹3,000; NextBanyan ₹750; brand pays ₹3,750.
    assert charge_for(300_000, 2000).fee_paise == 75_000
    assert charge_for(300_000, 2000).total_paise == 375_000


def test_fee_rounds_half_up_and_rejects_bad_input() -> None:
    assert fee_for(0, 2000) == 0
    assert fee_for(1, 2000) == 0  # 0.25 paise
    assert fee_for(2, 2000) == 1  # 0.5 paise rounds up
    assert fee_for(1_000_000, 0) == 0
    with pytest.raises(ValueError):
        fee_for(-1, 2000)
    with pytest.raises(ValueError):
        fee_for(100, 10_000)


@pytest.mark.parametrize("total", [1, 99, 100_000, 5_000_000, 5_000_001, 123_456_789])
@pytest.mark.parametrize("bps", [0, 1500, 2000, 3333])
def test_creator_budget_is_the_most_that_fits(total: int, bps: int) -> None:
    creator = creator_budget(total, bps)
    assert creator + fee_for(creator, bps) <= total
    assert creator + 1 + fee_for(creator + 1, bps) > total


def test_rupees_uses_indian_grouping() -> None:
    assert rupees(350_000) == "₹3,500"
    assert rupees(50_000_000) == "₹5,00,000"
    assert rupees(1_234_567_800) == "₹1,23,45,678"
    assert rupees(33_333) == "₹333.33"
    assert rupees(0) == "₹0"


def test_suggested_bonus_is_about_a_seventh_of_base() -> None:
    assert bonus_for_base(350_000) == 50_000  # the brief's ₹3,500 → ₹500
    assert bonus_for_base(600_000) == 85_000
    assert bonus_for_base(300_000) == 45_000


def test_bonus_condition_text() -> None:
    assert (
        bonus_condition(BonusMetric.link_clicks, 100, 24, "valid ticket-link clicks")
        == "100 valid ticket-link clicks in 24 hours after posting"
    )
    assert (
        bonus_condition(BonusMetric.conversions, 3, 168, "confirmed test drives")
        == "3 confirmed test drives in 7 days after posting"
    )
    assert bonus_condition(BonusMetric.conversions, 1, 48, None) == (
        "1 confirmed result in 2 days after posting"
    )
    assert bonus_condition(BonusMetric.none, 100, 24) is None


def test_industry_mixes_add_up() -> None:
    for template in TEMPLATES.values():
        assert sum(template.mix.values()) == 10_000, template.industry


@pytest.mark.parametrize(
    ("caption", "ok"),
    [
        ("#ad The group chat that takes three days to pick a showtime", True),
        ("Paid partnership with Sunrise Pictures. Book now!", True),
        ("Ad: booking link in bio", True),
        ("Sponsored | weekend plans sorted", True),
        ("Weekend plans sorted 🍿 #sponsored #telugu", True),
        ("Adding this to my watchlist", False),  # "Ad" inside a word doesn't count
        ("Such an #adventure this weekend", False),
        ("x" * 130 + " #ad", False),  # hidden after "… more"
        ("", False),
    ],
)
def test_ad_disclosure_check(caption: str, ok: bool) -> None:
    assert has_disclosure(caption) is ok


def test_local_relevance_beats_size() -> None:
    # §7①: a smaller Hyderabad page can be worth more to a Hyderabad brand than a big national one.
    local = score(
        LaunchSignals(geo=0.8, age=0.7, reach=reach_score(50_000), engagement=0.5, track=0, price=1)
    )
    national = score(
        LaunchSignals(
            geo=0.05, age=0.7, reach=reach_score(1_000_000), engagement=0.5, track=0, price=1
        )
    )
    assert local.total > national.total


def test_signal_helpers() -> None:
    assert reach_score(None) == 0 and reach_score(1_000) == 0 and reach_score(500_000) == 1
    assert 0 < reach_score(40_000) < 1
    assert engagement_score(None) == 0 and engagement_score(40) == 1
    assert track_score(0, 0) == 0
    assert track_score(10, 0) == 1
    assert track_score(5, 5) == pytest.approx(0.5)
    assert price_score(350_000, None) == 0.5
    assert price_score(350_000, 300_000) == 1
    assert price_score(350_000, 700_000) == 0.5
