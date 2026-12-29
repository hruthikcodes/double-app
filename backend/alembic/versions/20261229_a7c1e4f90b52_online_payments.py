"""online payments: pages opened at Razorpay for invoices and Launch Campaigns

Revision ID: a7c1e4f90b52
Revises: f4b8d2e65a19
Create Date: 2026-12-29 20:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a7c1e4f90b52"
down_revision: str | None = "f4b8d2e65a19"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "online_payments",
        sa.Column("invoice_id", sa.Uuid(), nullable=True),
        sa.Column("launch_campaign_id", sa.Uuid(), nullable=True),
        sa.Column("is_test", sa.Boolean(), nullable=False),
        sa.Column("amount_paise", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("link_id", sa.String(length=64), nullable=False),
        sa.Column("link_url", sa.String(length=300), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payment_id", sa.String(length=64), nullable=True),
        sa.Column("method", sa.String(length=32), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("problem", sa.String(length=300), nullable=True),
        sa.Column("started_by_user_id", sa.Uuid(), nullable=False),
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
        sa.CheckConstraint("amount_paise > 0", name=op.f("ck_online_payments_amount_positive")),
        sa.CheckConstraint(
            "is_test OR invoice_id IS NOT NULL OR launch_campaign_id IS NOT NULL",
            name=op.f("ck_online_payments_pays_for_something"),
        ),
        sa.CheckConstraint(
            "status IN ('open', 'paid', 'cancelled', 'expired')",
            name=op.f("ck_online_payments_payment_status"),
        ),
        sa.ForeignKeyConstraint(
            ["invoice_id"], ["invoices.id"], name=op.f("fk_online_payments_invoice_id_invoices")
        ),
        sa.ForeignKeyConstraint(
            ["launch_campaign_id"],
            ["launch_campaigns.id"],
            name=op.f("fk_online_payments_launch_campaign_id_launch_campaigns"),
        ),
        sa.ForeignKeyConstraint(
            ["started_by_user_id"],
            ["users.id"],
            name=op.f("fk_online_payments_started_by_user_id_users"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_online_payments")),
        sa.UniqueConstraint("link_id", name=op.f("uq_online_payments_link_id")),
        sa.UniqueConstraint("payment_id", name=op.f("uq_online_payments_payment_id")),
    )
    op.create_index(op.f("ix_online_payments_invoice_id"), "online_payments", ["invoice_id"])
    op.create_index(
        op.f("ix_online_payments_launch_campaign_id"), "online_payments", ["launch_campaign_id"]
    )
    op.create_index(op.f("ix_online_payments_status"), "online_payments", ["status"])


def downgrade() -> None:
    op.drop_table("online_payments")
