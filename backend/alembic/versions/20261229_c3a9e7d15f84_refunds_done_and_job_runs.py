"""Online payments: when a refund was made. And a record of each run of the hourly job

Revision ID: c3a9e7d15f84
Revises: b5d2f8c36e71
Create Date: 2026-12-29 23:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c3a9e7d15f84"
down_revision: str | None = "b5d2f8c36e71"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "online_payments", sa.Column("refunded_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "online_payments", sa.Column("refund_reference", sa.String(length=120), nullable=True)
    )
    op.create_table(
        "job_runs",
        sa.Column("name", sa.String(length=40), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "result",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("error", sa.String(length=500), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_job_runs")),
    )
    op.create_index("ix_job_runs_name_created", "job_runs", ["name", "created_at"])


def downgrade() -> None:
    op.drop_table("job_runs")
    op.drop_column("online_payments", "refund_reference")
    op.drop_column("online_payments", "refunded_at")
