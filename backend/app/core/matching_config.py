"""Matching ("Find influencers") weights and scoring rules — the single place to tune ranking.

score = 40 * locality_share_in_targets      (share of followers in the target areas, 0–1)
      + 15 * city_share                      (share of followers in the target city, 0–1)
      + 25 * age_share_in_targets            (share of followers in the target age brackets, 0–1)
      + 10 * niche_match                     (1 if any topic overlaps, else 0)
      + 10 * performance                     (past verified bills & conversion, 0 for new)

Every term is capped to [0, 1] before weighting, so the total is always 0–100.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class MatchWeights:
    locality: float = 40.0
    city: float = 15.0
    age: float = 25.0
    niche: float = 10.0
    performance: float = 10.0

    @property
    def total(self) -> float:
        return self.locality + self.city + self.age + self.niche + self.performance


WEIGHTS = MatchWeights()

# Performance = VOLUME_SHARE * min(1, verified_bills / BILLS_FOR_FULL_VOLUME)
#             + CONVERSION_SHARE * min(1, verified_bills / codes_issued)
BILLS_FOR_FULL_VOLUME = 100
VOLUME_SHARE = 0.5
CONVERSION_SHARE = 0.5

# How many ranked results "Find influencers" returns.
MAX_RESULTS = 50


def clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def performance_score(verified_bills: int, codes_issued: int) -> float:
    """0 for influencers with no verified sales yet."""
    if verified_bills <= 0:
        return 0.0
    volume = clamp01(verified_bills / BILLS_FOR_FULL_VOLUME)
    conversion = clamp01(verified_bills / codes_issued) if codes_issued > 0 else 0.0
    return VOLUME_SHARE * volume + CONVERSION_SHARE * conversion


@dataclass(frozen=True)
class Signals:
    locality_share: float
    city_share: float
    age_share: float
    niche_match: bool
    performance: float


@dataclass(frozen=True)
class Breakdown:
    locality: float
    city: float
    age: float
    niche: float
    performance: float

    @property
    def total(self) -> float:
        return round(self.locality + self.city + self.age + self.niche + self.performance, 1)


def score(signals: Signals, weights: MatchWeights = WEIGHTS) -> Breakdown:
    return Breakdown(
        locality=round(weights.locality * clamp01(signals.locality_share), 2),
        city=round(weights.city * clamp01(signals.city_share), 2),
        age=round(weights.age * clamp01(signals.age_share), 2),
        niche=weights.niche if signals.niche_match else 0.0,
        performance=round(weights.performance * clamp01(signals.performance), 2),
    )
