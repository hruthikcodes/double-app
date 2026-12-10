import pytest

from app.core.matching_config import (
    BILLS_FOR_FULL_VOLUME,
    WEIGHTS,
    Signals,
    performance_score,
    score,
)


def test_weights_add_up_to_100() -> None:
    assert WEIGHTS.total == 100
    assert (WEIGHTS.locality, WEIGHTS.city, WEIGHTS.age, WEIGHTS.niche, WEIGHTS.performance) == (
        40,
        15,
        25,
        10,
        10,
    )


def test_perfect_match_scores_100() -> None:
    s = score(Signals(1.0, 1.0, 1.0, True, 1.0))
    assert s.total == 100


def test_zero_match_scores_0() -> None:
    assert score(Signals(0, 0, 0, False, 0)).total == 0


def test_each_term_is_capped() -> None:
    s = score(
        Signals(locality_share=1.7, city_share=-0.2, age_share=2, niche_match=True, performance=5)
    )
    assert (s.locality, s.city, s.age, s.niche, s.performance) == (40, 0, 25, 10, 10)
    assert s.total == 85


def test_example_from_brief() -> None:
    # 18% in Chandanagar, 64% in Hyderabad, 71% aged 18–34, food match, new influencer.
    s = score(Signals(0.18, 0.64, 0.71, True, 0.0))
    assert s.locality == pytest.approx(7.2)
    assert s.city == pytest.approx(9.6)
    assert s.age == pytest.approx(17.75)
    assert s.total == pytest.approx(44.55, abs=0.06)


def test_performance_score() -> None:
    assert performance_score(0, 0) == 0
    assert performance_score(0, 50) == 0
    # 50 bills from 100 codes: half volume, half conversion.
    assert performance_score(50, 100) == pytest.approx(0.5 * 0.5 + 0.5 * 0.5)
    # Volume and conversion are both capped at 1.
    assert performance_score(BILLS_FOR_FULL_VOLUME * 3, 10) == pytest.approx(1.0)
    # Bills without codes (shouldn't happen) only count volume.
    assert performance_score(10, 0) == pytest.approx(0.5 * 0.1)


def test_more_local_followers_rank_higher() -> None:
    near = score(Signals(0.30, 0.6, 0.6, True, 0))
    far = score(Signals(0.05, 0.9, 0.6, True, 0))
    assert near.total > far.total
