"""Admin-editable platform settings (fee per bill, fee cap, defaults).

Fee values are *copied onto each campaign* when it is created, so changing them never alters
existing campaigns.
"""

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import PlatformSetting
from app.services import audit


@dataclass(frozen=True)
class SettingSpec:
    default: int
    minimum: int
    maximum: int
    label: str
    help: str


SPECS: dict[str, SettingSpec] = {
    "fee_per_bill_paise": SettingSpec(
        3000,
        0,
        1_000_000,
        "NextBanyan fee per verified bill",
        "Pilot price ₹30. Copied onto new campaigns; existing campaigns keep their fee.",
    ),
    "fee_cap_paise": SettingSpec(
        150000,
        0,
        100_000_000,
        "NextBanyan fee cap per campaign",
        "Pilot cap ₹1,500. Bills after the cap carry no NextBanyan fee.",
    ),
    "default_refund_window_days": SettingSpec(
        3,
        0,
        30,
        "Default refund window (days)",
        "Bills are verified this many days after the sale unless refunded.",
    ),
    "default_code_expiry_hours": SettingSpec(
        72, 1, 720, "Default code expiry (hours)", "How long a customer's code stays valid."
    ),
    "launch_fee_bps": SettingSpec(
        2000,
        0,
        5000,
        "Launch Campaign fee",
        "NextBanyan's share of what the brand pays (creators + fee); 20% to start. Charged on work "
        "actually delivered. Copied onto new launch campaigns.",
    ),
    "launch_offer_expiry_hours": SettingSpec(
        24,
        1,
        168,
        "Launch offer expiry (hours)",
        "How long a page has to accept an offer before it goes to the next best page.",
    ),
    "invoice_tax_bps": SettingSpec(
        0,
        0,
        5000,
        "Invoice tax rate",
        "Keep at 0% until tax (e.g. 18% GST) is set up with your accountant.",
    ),
}


def get_all(db: Session) -> dict[str, int]:
    stored = {row.key: row.value for row in db.scalars(select(PlatformSetting))}
    return {key: int(stored.get(key, spec.default)) for key, spec in SPECS.items()}


def get(db: Session, key: str) -> int:
    spec = SPECS[key]
    row = db.get(PlatformSetting, key)
    return int(row.value) if row is not None else spec.default


def update(
    db: Session, changes: dict[str, Any], actor_id: uuid.UUID, ip: str | None = None
) -> dict[str, int]:
    for key, value in changes.items():
        spec = SPECS.get(key)
        if spec is None:
            raise AppError(400, "unknown_setting", f"Unknown setting: {key}.")
        if not isinstance(value, int) or isinstance(value, bool):
            raise AppError(422, "validation_error", f"{spec.label} must be a whole number.")
        if not spec.minimum <= value <= spec.maximum:
            raise AppError(
                422,
                "validation_error",
                f"{spec.label} must be between {spec.minimum} and {spec.maximum}.",
            )
        row = db.get(PlatformSetting, key)
        old = int(row.value) if row is not None else spec.default
        if row is None:
            db.add(PlatformSetting(key=key, value=value, updated_by_user_id=actor_id))
        else:
            row.value = value
            row.updated_by_user_id = actor_id
        if old != value:
            audit.record(
                db,
                actor_id=actor_id,
                action="settings.updated",
                entity_type="platform_setting",
                entity_id=key,
                data={"old": old, "new": value},
                ip=ip,
            )
    db.commit()
    return get_all(db)


def seed_defaults(db: Session) -> int:
    """Insert missing settings with their defaults. Returns how many were added."""
    existing = set(db.scalars(select(PlatformSetting.key)))
    added = 0
    for key, spec in SPECS.items():
        if key not in existing:
            db.add(PlatformSetting(key=key, value=spec.default))
            added += 1
    return added
