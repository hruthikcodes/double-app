from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.security import hmac_hash
from app.core.validators import normalize_handle, normalize_indian_phone, slugify
from app.data.geo import CITIES
from app.models import City, Locality, PlatformSetting
from app.services.seed import seed_reference_data


def test_seed_is_idempotent(db: Session) -> None:
    again = seed_reference_data(db)
    assert (again.cities, again.localities, again.settings) == (0, 0, 0)
    assert db.scalar(select(func.count()).select_from(City)) == len(CITIES)
    hyd = db.scalar(select(City).where(City.name == "Hyderabad"))
    assert hyd is not None
    names = set(db.scalars(select(Locality.name).where(Locality.city_id == hyd.id)))
    assert len(names) == 20 and {"Chandanagar", "Miyapur", "KPHB", "Hitech City"} <= names
    assert {s.key for s in db.scalars(select(PlatformSetting))} >= {
        "fee_per_bill_paise",
        "fee_cap_paise",
        "default_refund_window_days",
        "default_code_expiry_hours",
    }


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("9876543210", "9876543210"),
        ("+91 98765 43210", "9876543210"),
        ("098765-43210", "9876543210"),
        ("91-6000000000", "6000000000"),
    ],
)
def test_phone_normalisation(raw: str, expected: str) -> None:
    assert normalize_indian_phone(raw) == expected


@pytest.mark.parametrize("raw", ["12345", "5876543210", "98765432100", "abcdefghij", ""])
def test_phone_rejects_invalid(raw: str) -> None:
    with pytest.raises(ValueError):
        normalize_indian_phone(raw)


def test_handles_and_slugs() -> None:
    assert normalize_handle("@FoodieRaj") == "foodieraj"
    assert normalize_handle("hyd.eats_99") == "hyd.eats_99"
    assert normalize_handle("_raj_") == "_raj_"  # common on Instagram
    for bad in ["ab", ".raj", "raj.", "raj kumar", "x" * 31]:
        with pytest.raises(ValueError):
            normalize_handle(bad)
    assert slugify("Café Mocha") == "cafe-mocha"
    assert slugify("  !!  ") == "x"


def test_hmac_hash_is_keyed_and_stable() -> None:
    a = hmac_hash("9876543210", "phone")
    assert a == hmac_hash("9876543210", "phone")
    assert a != hmac_hash("9876543210", "ip")
    assert len(a) == 64 and "9876543210" not in a


def test_ist_periods() -> None:
    # 2026-01-31 20:00 UTC is 2026-02-01 01:30 in India.
    assert clock.period_of(datetime(2026, 1, 31, 20, 0, tzinfo=UTC)) == "2026-02"
    start, end = clock.period_bounds("2026-12")
    assert start == datetime(2026, 11, 30, 18, 30, tzinfo=UTC)
    assert end == datetime(2026, 12, 31, 18, 30, tzinfo=UTC)
    day_start, day_end = clock.ist_today_bounds(datetime(2026, 3, 10, 19, 0, tzinfo=UTC))
    assert day_start == datetime(2026, 3, 10, 18, 30, tzinfo=UTC)
    assert (day_end - day_start).days == 1


def test_clock_advance_and_reset() -> None:
    from datetime import timedelta

    before = clock.now()
    clock.advance(timedelta(days=3))
    assert clock.now() - before >= timedelta(days=3)
    clock.reset()
    assert clock.now() - before < timedelta(seconds=5)
