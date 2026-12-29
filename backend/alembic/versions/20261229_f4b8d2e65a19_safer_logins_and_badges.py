"""safer logins and verified badges: pause after wrong passwords, end sessions on password change,
remember the numbers the team approved

Revision ID: f4b8d2e65a19
Revises: e2f7a9c41b38
Create Date: 2026-12-29 19:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "f4b8d2e65a19"
down_revision: str | None = "e2f7a9c41b38"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users", sa.Column("failed_logins", sa.Integer(), server_default="0", nullable=False)
    )
    op.add_column("users", sa.Column("login_paused_until", sa.DateTime(timezone=True)))
    op.add_column("users", sa.Column("sessions_valid_from", sa.DateTime(timezone=True)))
    op.add_column("influencer_profiles", sa.Column("approved_numbers", postgresql.JSONB()))


def downgrade() -> None:
    op.drop_column("influencer_profiles", "approved_numbers")
    op.drop_column("users", "sessions_valid_from")
    op.drop_column("users", "login_paused_until")
    op.drop_column("users", "failed_logins")
