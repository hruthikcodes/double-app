"""meme designers: a new kind of account, portfolios, and designs pages can post

Revision ID: d91e5c7a2f60
Revises: c3a85f0b7d42
Create Date: 2026-12-29 17:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d91e5c7a2f60"
down_revision: str | None = "c3a85f0b7d42"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PAGE_TYPES = (
    "influencer",
    "meme_page",
    "movie_page",
    "city_page",
    "auto_page",
    "college_page",
    "fashion_page",
    "news_page",
)
TABLES = ("influencer_profiles", "launch_lines")


def _set_types(values: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{v}'" for v in values)
    for table in TABLES:
        name = f"ck_{table}_account_type"
        op.drop_constraint(op.f(name), table, type_="check")
        op.create_check_constraint(op.f(name), table, f"account_type IN ({allowed})")


def upgrade() -> None:
    _set_types((*PAGE_TYPES, "designer"))
    op.create_table(
        "portfolio_images",
        sa.Column("influencer_id", sa.Uuid(), nullable=False),
        sa.Column("path", sa.String(length=300), nullable=False),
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
            name=op.f("fk_portfolio_images_influencer_id_influencer_profiles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_portfolio_images")),
    )
    op.create_index(
        op.f("ix_portfolio_images_influencer_id"), "portfolio_images", ["influencer_id"]
    )
    op.add_column("launch_submissions", sa.Column("design_id", sa.Uuid(), nullable=True))
    op.create_index(op.f("ix_launch_submissions_design_id"), "launch_submissions", ["design_id"])
    op.create_foreign_key(
        op.f("fk_launch_submissions_design_id_launch_submissions"),
        "launch_submissions",
        "launch_submissions",
        ["design_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_launch_submissions_design_id_launch_submissions"),
        "launch_submissions",
        type_="foreignkey",
    )
    op.drop_index(op.f("ix_launch_submissions_design_id"), table_name="launch_submissions")
    op.drop_column("launch_submissions", "design_id")
    op.drop_index(op.f("ix_portfolio_images_influencer_id"), table_name="portfolio_images")
    op.drop_table("portfolio_images")
    # Fails if designers exist: remove or change them first, so nobody's account silently changes.
    _set_types(PAGE_TYPES)
