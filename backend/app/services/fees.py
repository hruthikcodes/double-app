"""Who earns what — the only place commission and NextBanyan fees are calculated (BRIEF §1.2, §7.7).

Money is integer paise and percentages are basis points, so every result is exact.
"""

from typing import NamedTuple

from app.models.enums import PricingPlan


class Split(NamedTuple):
    commission: int
    double_fee: int
    business_net: int


def commission_for(bill_paise: int, commission_bps: int) -> int:
    """round_half_up(bill × bps / 10000) using integers only."""
    if bill_paise < 0 or commission_bps < 0:
        raise ValueError("Bill and commission must not be negative.")
    return (bill_paise * commission_bps + 5000) // 10000


def calculate_split(
    bill_paise: int,
    commission_bps: int,
    fee_per_bill_paise: int,
    fee_cap_paise: int | None,
    fees_already_charged_paise: int,
    pricing_plan: PricingPlan | str,
) -> Split:
    """Split one bill into (influencer commission, NextBanyan fee, what the business keeps).

    - Branches on the `subscription` plan pay no per-bill fee.
    - The NextBanyan fee stops at the campaign cap: the bill that crosses the cap pays only the
      remainder, later bills pay ₹0. `fee_cap_paise=None` means no cap.
    """
    commission = commission_for(bill_paise, commission_bps)
    if PricingPlan(pricing_plan) == PricingPlan.subscription:
        fee = 0
    elif fee_cap_paise is None:
        fee = fee_per_bill_paise
    else:
        fee = max(0, min(fee_per_bill_paise, fee_cap_paise - fees_already_charged_paise))
    return Split(commission, fee, bill_paise - commission - fee)
