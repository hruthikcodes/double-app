"""Instagram connection: accounts connected by their owner, and post numbers read from them

Revision ID: b5d2f8c36e71
Revises: a7c1e4f90b52
Create Date: 2026-12-29 21:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b5d2f8c36e71"
down_revision: str | None = "a7c1e4f90b52"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "instagram_accounts",
        sa.Column("influencer_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.String(length=32), nullable=False),
        sa.Column("login_id", sa.String(length=32), nullable=False),
        sa.Column("username", sa.String(length=64), nullable=False),
        sa.Column("followers", sa.Integer(), nullable=True),
        sa.Column("token", sa.Text(), nullable=True),
        sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tried_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("needs_login", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["influencer_id"],
            ["influencer_profiles.id"],
            name=op.f("fk_instagram_accounts_influencer_id_influencer_profiles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_instagram_accounts")),
        sa.UniqueConstraint(
            "influencer_id", "user_id", name=op.f("uq_instagram_accounts_influencer_id_user_id")
        ),
    )
    op.create_index(op.f("ix_instagram_accounts_user_id"), "instagram_accounts", ["user_id"])
    op.create_index(op.f("ix_instagram_accounts_login_id"), "instagram_accounts", ["login_id"])
    for name, column in (("page", "influencer_id"), ("account", "user_id")):
        op.create_index(
            f"uq_instagram_accounts_{name}",
            "instagram_accounts",
            [column],
            unique=True,
            postgresql_where=sa.text("token IS NOT NULL"),
        )
    op.add_column(
        "launch_bookings",
        sa.Column(
            "metrics_from_instagram", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
    )
    op.add_column("launch_bookings", sa.Column("instagram_media_id", sa.String(length=32)))


def downgrade() -> None:
    op.drop_column("launch_bookings", "instagram_media_id")
    op.drop_column("launch_bookings", "metrics_from_instagram")
    op.drop_table("instagram_accounts")
