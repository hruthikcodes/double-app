"""Launch Campaign page ranking — the single place to tune it (LocalPulse brief §7①).

score = 30 * geo         share of followers in the target cities/states (1 when nationwide)
      + 20 * age         share of followers in the target ages (1 when any age)
      + 20 * reach       median reach of recent posts, log scale: 1K → 0, 500K → 1
      + 10 * engagement  shares per 1,000 people reached: 20 or more → 1
      + 10 * track       Launch Campaign record: half volume, half delivering what was accepted
      + 10 * price       1 when the page's usual rate fits the offer, else offer ÷ rate

Shares and a log scale mean relevance beats size: a Hyderabad meme page with 80% local followers and
50K reach outranks a nationwide page with 1M reach and 5% local followers for a Hyderabad brand.

Hard filters come first: a verified page whose ownership is confirmed, the line's account type, a
language the campaign needs (when it names any), content no edgier than the brand allows, and not
already asked for that wave.

Meme designers have no audience, so they're ranked by what matters for a design (same hard filters):

score = 50 * track       Launch Campaign record, as above
      + 30 * price       as above, with their price per design
      + 20 * portfolio   pieces of work checked by the NextBanyan team: 6 or more → 1
"""

import math
from dataclasses import dataclass, fields


@dataclass(frozen=True)
class LaunchWeights:
    geo: float = 30.0
    age: float = 20.0
    reach: float = 20.0
    engagement: float = 10.0
    track: float = 10.0
    price: float = 10.0


WEIGHTS = LaunchWeights()


@dataclass(frozen=True)
class DesignerWeights:
    track: float = 50.0
    price: float = 30.0
    portfolio: float = 20.0


DESIGNER_WEIGHTS = DesignerWeights()
PORTFOLIO_FULL = 6  # pieces for a full portfolio score

REACH_FLOOR = 1_000  # scores 0
REACH_FULL = 500_000  # scores 1
SHARES_PER_1K_FULL = 20  # shares per 1,000 reached for a full engagement score
DELIVERIES_FOR_FULL_VOLUME = 10
VERIFIED_REACH_MIN_SAMPLES = 2  # confirmed posts needed before they replace self-reported reach
UNKNOWN_PRICE_SCORE = 0.5  # pages that list no rate


def clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def reach_score(reach: int | None) -> float:
    if not reach or reach <= REACH_FLOOR:
        return 0.0
    return clamp01(
        (math.log10(reach) - math.log10(REACH_FLOOR))
        / (math.log10(REACH_FULL) - math.log10(REACH_FLOOR))
    )


def shares_per_1k(shares: int | None, reach: int | None) -> float | None:
    if shares is None or not reach:
        return None
    return shares * 1000 / reach


def engagement_score(per_1k: float | None) -> float:
    return 0.0 if per_1k is None else clamp01(per_1k / SHARES_PER_1K_FULL)


def track_score(delivered: int, dropped: int) -> float:
    """Half volume of delivered posts, half the share of accepted bookings actually delivered."""
    if delivered + dropped == 0:
        return 0.0
    volume = clamp01(delivered / DELIVERIES_FOR_FULL_VOLUME)
    reliability = delivered / (delivered + dropped)
    return 0.5 * volume + 0.5 * reliability


def price_score(offer_paise: int, rate_paise: int | None) -> float:
    if not rate_paise:
        return UNKNOWN_PRICE_SCORE
    return 1.0 if rate_paise <= offer_paise else clamp01(offer_paise / rate_paise)


@dataclass(frozen=True)
class LaunchSignals:
    geo: float
    age: float
    reach: float
    engagement: float
    track: float
    price: float


@dataclass(frozen=True)
class LaunchBreakdown:
    geo: float
    age: float
    reach: float
    engagement: float
    track_record: float
    price: float
    portfolio: float = 0.0  # designers only

    @property
    def total(self) -> float:
        return round(sum(getattr(self, f.name) for f in fields(self)), 1)


def score(signals: LaunchSignals, weights: LaunchWeights = WEIGHTS) -> LaunchBreakdown:
    return LaunchBreakdown(
        geo=round(weights.geo * clamp01(signals.geo), 2),
        age=round(weights.age * clamp01(signals.age), 2),
        reach=round(weights.reach * clamp01(signals.reach), 2),
        engagement=round(weights.engagement * clamp01(signals.engagement), 2),
        track_record=round(weights.track * clamp01(signals.track), 2),
        price=round(weights.price * clamp01(signals.price), 2),
    )


def designer_score(
    track: float, price: float, pieces: int, weights: DesignerWeights = DESIGNER_WEIGHTS
) -> LaunchBreakdown:
    return LaunchBreakdown(
        geo=0.0,
        age=0.0,
        reach=0.0,
        engagement=0.0,
        track_record=round(weights.track * clamp01(track), 2),
        price=round(weights.price * clamp01(price), 2),
        portfolio=round(weights.portfolio * clamp01(pieces / PORTFOLIO_FULL), 2),
    )
