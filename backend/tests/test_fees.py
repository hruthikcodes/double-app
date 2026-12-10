"""BRIEF §7.7 — the fee rules, exactly."""

import pytest

from app.models.enums import PricingPlan
from app.services.fees import calculate_split, commission_for

PER_BILL = PricingPlan.per_bill
FEE = 3000  # ₹30
CAP = 150000  # ₹1,500


def run_bills(n: int, *, cap: int | None = CAP, fee: int = FEE, bill: int = 60000) -> list[int]:
    charged, fees = 0, []
    for _ in range(n):
        split = calculate_split(bill, 1000, fee, cap, charged, PER_BILL)
        fees.append(split.double_fee)
        charged += split.double_fee
    return fees


def test_receipt_example_600_at_10_percent() -> None:
    assert calculate_split(60000, 1000, FEE, CAP, 0, PER_BILL) == (6000, 3000, 51000)


def test_40_bills_total_1200() -> None:
    assert sum(run_bills(40)) == 120000


def test_60_bills_capped_at_1500() -> None:
    fees = run_bills(60)
    assert sum(fees) == 150000
    assert sum(fees[:50]) == 150000  # the 50th bill takes the total to exactly ₹1,500
    assert fees[49] == 3000
    assert fees[50:] == [0] * 10  # later bills pay ₹0


def test_cap_crossing_charges_only_the_remainder() -> None:
    fees = run_bills(40, cap=100000)  # cap ₹1,000 with ₹30 bills
    assert sum(fees[:33]) == 99000
    assert fees[33] == 1000  # the 34th bill pays ₹10
    assert fees[34:] == [0] * 6
    assert sum(fees) == 100000


def test_subscription_branch_pays_no_double_fee() -> None:
    split = calculate_split(60000, 1000, FEE, CAP, 0, PricingPlan.subscription)
    assert split == (6000, 0, 54000)
    assert calculate_split(60000, 1000, FEE, CAP, 0, "subscription").double_fee == 0


def test_rounding_of_odd_amounts() -> None:
    # ₹333.33 at 10% = ₹33.333 → ₹33.33
    assert calculate_split(33333, 1000, FEE, CAP, 0, PER_BILL) == (3333, 3000, 27000)
    # ₹333.35 at 10% = ₹33.335 → rounds half up to ₹33.34
    assert commission_for(33335, 1000) == 3334
    # ₹600 at 12% (the §12 counter-offer) = ₹72
    assert commission_for(60000, 1200) == 7200
    # 12.5% of ₹99.99 = ₹12.49875 → ₹12.50
    assert commission_for(9999, 1250) == 1250
    # Results are always integers (paise), never floats.
    assert all(isinstance(v, int) for v in calculate_split(33333, 1234, 2999, 99999, 7, PER_BILL))


def test_no_cap_and_already_over_cap() -> None:
    assert calculate_split(60000, 1000, FEE, None, 10**9, PER_BILL).double_fee == 3000
    assert calculate_split(60000, 1000, FEE, CAP, CAP + 500, PER_BILL).double_fee == 0


def test_invalid_input() -> None:
    with pytest.raises(ValueError):
        commission_for(-1, 1000)
