"""the product is now called NextBanyan: move stored codes to the new prefixes

Revision ID: b7d41c0a5e11
Revises: 90d8bf0e0200
Create Date: 2026-12-29 11:00:00.000000+00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "b7d41c0a5e11"
down_revision: str | None = "90d8bf0e0200"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _swap(offer_from: str, offer_to: str, bio_from: str, bio_to: str) -> None:
    # Only the prefix changes. The random part stays, so a code already shown to a customer or
    # pasted into a bio is still recognisable (services/codes.py accepts both offer prefixes).
    op.execute(
        f"UPDATE offer_codes SET code = '{offer_to}' || right(code, 6) "
        f"WHERE code LIKE '{offer_from}%'"
    )
    op.execute(
        f"UPDATE influencer_profiles SET ownership_code = '{bio_to}' || right(ownership_code, 6) "
        f"WHERE ownership_code LIKE '{bio_from}%'"
    )


def upgrade() -> None:
    _swap("DBL-", "NXB-", "DOUBLE-", "BANYAN-")
    op.execute(
        "UPDATE users SET full_name = 'NextBanyan Admin (demo)' "
        "WHERE full_name = 'Double Admin (demo)' AND email = 'admin@demo.example.com'"
    )


def downgrade() -> None:
    _swap("NXB-", "DBL-", "BANYAN-", "DOUBLE-")
    op.execute(
        "UPDATE users SET full_name = 'Double Admin (demo)' "
        "WHERE full_name = 'NextBanyan Admin (demo)' AND email = 'admin@demo.example.com'"
    )
