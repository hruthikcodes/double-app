"""email and WhatsApp updates: confirmed addresses, and where each person wants notifications

Revision ID: e2f7a9c41b38
Revises: d91e5c7a2f60
Create Date: 2026-12-29 18:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e2f7a9c41b38"
down_revision: str | None = "d91e5c7a2f60"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("email_verified_at", sa.DateTime(timezone=True)))
    op.create_table(
        "update_channels",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("address", sa.String(length=64), nullable=True),
        sa.Column("sent_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failures", sa.Integer(), server_default="0", nullable=False),
        sa.Column("retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(length=300), nullable=True),
        sa.Column("link_code_hash", sa.String(length=64), nullable=True),
        sa.Column("link_code_expires_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.CheckConstraint("kind IN ('email', 'whatsapp')", name=op.f("ck_update_channels_kind")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_update_channels_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_update_channels")),
        sa.UniqueConstraint("link_code_hash", name=op.f("uq_update_channels_link_code_hash")),
        sa.UniqueConstraint("user_id", "kind", name=op.f("uq_update_channels_user_id_kind")),
    )
    op.create_index(op.f("ix_update_channels_address"), "update_channels", ["address"])


def downgrade() -> None:
    op.drop_index(op.f("ix_update_channels_address"), table_name="update_channels")
    op.drop_table("update_channels")
    op.drop_column("users", "email_verified_at")
