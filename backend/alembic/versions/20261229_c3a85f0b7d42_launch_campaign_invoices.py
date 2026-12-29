"""invoices for Launch Campaigns

Revision ID: c3a85f0b7d42
Revises: b7d41c0a5e11
Create Date: 2026-12-29 14:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c3a85f0b7d42"
down_revision: str | None = "b7d41c0a5e11"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("invoices", sa.Column("launch_campaign_id", sa.Uuid(), nullable=True))
    op.create_index(
        op.f("ix_invoices_launch_campaign_id"), "invoices", ["launch_campaign_id"], unique=False
    )
    op.create_foreign_key(
        op.f("fk_invoices_launch_campaign_id_launch_campaigns"),
        "invoices",
        "launch_campaigns",
        ["launch_campaign_id"],
        ["id"],
    )
    for column in ("base_invoice_id", "bonus_invoice_id"):
        op.add_column("launch_bookings", sa.Column(column, sa.Uuid(), nullable=True))
        op.create_index(
            op.f(f"ix_launch_bookings_{column}"), "launch_bookings", [column], unique=False
        )
        op.create_foreign_key(
            op.f(f"fk_launch_bookings_{column}_invoices"),
            "launch_bookings",
            "invoices",
            [column],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    for column in ("bonus_invoice_id", "base_invoice_id"):
        op.drop_constraint(
            op.f(f"fk_launch_bookings_{column}_invoices"), "launch_bookings", type_="foreignkey"
        )
        op.drop_index(op.f(f"ix_launch_bookings_{column}"), table_name="launch_bookings")
        op.drop_column("launch_bookings", column)
    op.drop_constraint(
        op.f("fk_invoices_launch_campaign_id_launch_campaigns"), "invoices", type_="foreignkey"
    )
    op.drop_index(op.f("ix_invoices_launch_campaign_id"), table_name="invoices")
    op.drop_column("invoices", "launch_campaign_id")
