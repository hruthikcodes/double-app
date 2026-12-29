"""Launch Campaign money: NextBanyan's fee and plan totals. Integers only (paise and basis points).

NextBanyan's fee is a share of everything the brand pays (creators + fee), as in the LocalPulse
brief:
10 meme pages × (₹3,500 base + ₹500 bonus) = ₹40,000 for creators; a 20% fee is ₹10,000; the cap
the brand can pay is ₹50,000 before tax.

Meme designers are creators too: a ₹500 design and a ₹2,500 post carry a ₹750 fee, ₹3,750 in all.

The brand is quoted that cap, but charged only for what was earned: base fees of verified posts,
bonuses actually earned, and the fee on those. Unfilled slots and unearned bonuses are not charged.
"""

from collections.abc import Iterable
from dataclasses import dataclass

BPS = 10_000


def _group_indian(n: int) -> str:
    """1234567 → '12,34,567' (lakh/crore grouping, like the frontend's en-IN format)."""
    digits = str(n)
    if len(digits) <= 3:
        return digits
    head, tail = digits[:-3], digits[-3:]
    groups: list[str] = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join(groups) + "," + tail


def rupees(paise: int) -> str:
    """350000 → '₹3,500'; 50000000 → '₹5,00,000'; 33333 → '₹333.33'."""
    sign = "-" if paise < 0 else ""
    whole, frac = divmod(abs(paise), 100)
    return f"{sign}₹{_group_indian(whole)}" + (f".{frac:02d}" if frac else "")


def fee_for(creator_paise: int, fee_bps: int) -> int:
    """Fee that makes `fee_bps` of the brand's total: creator × bps / (10000 - bps), half up."""
    if creator_paise < 0:
        raise ValueError("Creator spend can't be negative.")
    if not 0 <= fee_bps < BPS:
        raise ValueError("The fee must be at least 0% and below 100%.")
    den = BPS - fee_bps
    return (2 * creator_paise * fee_bps + den) // (2 * den)


def creator_budget(total_paise: int, fee_bps: int) -> int:
    """The most creator spend that fits in `total_paise` once NextBanyan's fee is added."""
    if total_paise <= 0:
        return 0
    creator = total_paise * (BPS - fee_bps) // BPS
    while creator > 0 and creator + fee_for(creator, fee_bps) > total_paise:
        creator -= 1
    while creator + 1 + fee_for(creator + 1, fee_bps) <= total_paise:
        creator += 1
    return creator


@dataclass(frozen=True)
class PlanLine:
    pages: int
    base_paise: int
    bonus_paise: int
    is_design: bool = False  # then `pages` counts designs


@dataclass(frozen=True)
class PlanTotals:
    pages: int  # not counting designers
    designs: int
    design_paise: int  # every design, if they're all approved
    base_paise: int  # every page's base fee, if every page delivers
    bonus_paise: int  # every bonus, if every page earns one
    creator_paise: int
    fee_paise: int
    total_paise: int  # the cap: the most the brand can pay (before tax)


def plan_totals(lines: Iterable[PlanLine], fee_bps: int) -> PlanTotals:
    lines = list(lines)
    posts = [line for line in lines if not line.is_design]
    designs = [line for line in lines if line.is_design]
    base = sum(line.pages * line.base_paise for line in posts)
    bonus = sum(line.pages * line.bonus_paise for line in posts)
    design = sum(line.pages * line.base_paise for line in designs)
    creators = base + bonus + design
    fee = fee_for(creators, fee_bps)
    return PlanTotals(
        pages=sum(line.pages for line in posts),
        designs=sum(line.pages for line in designs),
        design_paise=design,
        base_paise=base,
        bonus_paise=bonus,
        creator_paise=creators,
        fee_paise=fee,
        total_paise=creators + fee,
    )


@dataclass(frozen=True)
class Charge:
    """What the brand owes for work actually done."""

    creator_paise: int
    fee_paise: int
    total_paise: int


def charge_for(earned_creator_paise: int, fee_bps: int) -> Charge:
    fee = fee_for(earned_creator_paise, fee_bps)
    return Charge(earned_creator_paise, fee, earned_creator_paise + fee)
