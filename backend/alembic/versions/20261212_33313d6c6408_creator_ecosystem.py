"""creator ecosystem: page types, languages, rates, reach, ownership check, brand categories

Revision ID: 33313d6c6408
Revises: c2d4812158a4
Create Date: 2026-12-12 06:03:17.385482+00:00
"""

import secrets
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "33313d6c6408"
down_revision: str | None = "c2d4812158a4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_CATEGORIES = ("cafe", "restaurant", "bakery", "salon", "gym", "retail", "other")
NEW_CATEGORIES = (
    "cafe",
    "restaurant",
    "bakery",
    "salon",
    "gym",
    "retail",
    "film",
    "agency",
    "automobile",
    "beauty",
    "fashion",
    "events",
    "app",
    "other",
)
CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTVWXYZ"  # same as offer codes (app/services/codes.py)


def _in_list(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def upgrade() -> None:
    op.add_column(
        "influencer_profiles",
        sa.Column(
            "account_type",
            sa.Enum(
                "influencer",
                "meme_page",
                "movie_page",
                "city_page",
                "auto_page",
                "college_page",
                "fashion_page",
                "news_page",
                name="account_type",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            server_default="influencer",
            nullable=False,
        ),
    )
    op.add_column(
        "influencer_profiles",
        sa.Column(
            "languages",
            postgresql.ARRAY(sa.String(length=16)),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
    )
    op.add_column(
        "influencer_profiles",
        sa.Column(
            "content_rating",
            sa.Enum(
                "family",
                "general",
                "mature",
                name="content_rating",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            server_default="general",
            nullable=False,
        ),
    )
    op.add_column("influencer_profiles", sa.Column("median_reach", sa.Integer(), nullable=True))
    op.add_column("influencer_profiles", sa.Column("avg_shares", sa.Integer(), nullable=True))
    op.add_column(
        "influencer_profiles", sa.Column("rate_post_paise", sa.BigInteger(), nullable=True)
    )
    op.add_column(
        "influencer_profiles", sa.Column("rate_story_paise", sa.BigInteger(), nullable=True)
    )
    op.add_column(
        "influencer_profiles", sa.Column("rate_reel_paise", sa.BigInteger(), nullable=True)
    )
    op.add_column(
        "influencer_profiles", sa.Column("payout_upi", sa.String(length=100), nullable=True)
    )
    op.add_column(
        "influencer_profiles", sa.Column("ownership_code", sa.String(length=16), nullable=True)
    )
    op.add_column(
        "influencer_profiles",
        sa.Column("ownership_verified_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        op.f("ix_influencer_profiles_account_type"),
        "influencer_profiles",
        ["account_type"],
        unique=False,
    )
    op.create_unique_constraint(
        op.f("uq_influencer_profiles_ownership_code"), "influencer_profiles", ["ownership_code"]
    )
    # Autogenerate doesn't see new CHECK constraints on existing tables.
    op.create_check_constraint(
        op.f("ck_influencer_profiles_stats_nonneg"),
        "influencer_profiles",
        "(median_reach IS NULL OR median_reach >= 0) AND (avg_shares IS NULL OR avg_shares >= 0)",
    )
    op.create_check_constraint(
        op.f("ck_influencer_profiles_rates_nonneg"),
        "influencer_profiles",
        "(rate_post_paise IS NULL OR rate_post_paise >= 0)"
        " AND (rate_story_paise IS NULL OR rate_story_paise >= 0)"
        " AND (rate_reel_paise IS NULL OR rate_reel_paise >= 0)",
    )

    # Brands and agencies (film, agency, automobile, …) join the local business categories.
    op.drop_constraint(op.f("ck_businesses_business_category"), "businesses", type_="check")
    op.create_check_constraint(
        op.f("ck_businesses_business_category"),
        "businesses",
        _in_list("category", NEW_CATEGORIES),
    )

    # Every existing creator gets a bio code for the ownership check.
    conn = op.get_bind()
    ids = conn.execute(
        sa.text("SELECT id FROM influencer_profiles WHERE ownership_code IS NULL")
    ).scalars()
    used: set[str] = set()
    for profile_id in ids:
        code = ""
        while not code or code in used:
            code = "DOUBLE-" + "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
        used.add(code)
        conn.execute(
            sa.text("UPDATE influencer_profiles SET ownership_code = :code WHERE id = :id"),
            {"code": code, "id": profile_id},
        )


def downgrade() -> None:
    op.execute(
        "UPDATE businesses SET category = 'other' WHERE category NOT IN "
        f"({', '.join(repr(v) for v in OLD_CATEGORIES)})"
    )
    op.drop_constraint(op.f("ck_businesses_business_category"), "businesses", type_="check")
    op.create_check_constraint(
        op.f("ck_businesses_business_category"),
        "businesses",
        _in_list("category", OLD_CATEGORIES),
    )
    op.drop_constraint(
        op.f("ck_influencer_profiles_rates_nonneg"), "influencer_profiles", type_="check"
    )
    op.drop_constraint(
        op.f("ck_influencer_profiles_stats_nonneg"), "influencer_profiles", type_="check"
    )
    op.drop_constraint(
        op.f("uq_influencer_profiles_ownership_code"), "influencer_profiles", type_="unique"
    )
    op.drop_index(op.f("ix_influencer_profiles_account_type"), table_name="influencer_profiles")
    op.drop_column("influencer_profiles", "ownership_verified_at")
    op.drop_column("influencer_profiles", "ownership_code")
    op.drop_column("influencer_profiles", "payout_upi")
    op.drop_column("influencer_profiles", "rate_reel_paise")
    op.drop_column("influencer_profiles", "rate_story_paise")
    op.drop_column("influencer_profiles", "rate_post_paise")
    op.drop_column("influencer_profiles", "avg_shares")
    op.drop_column("influencer_profiles", "median_reach")
    op.drop_column("influencer_profiles", "content_rating")
    op.drop_column("influencer_profiles", "languages")
    op.drop_column("influencer_profiles", "account_type")
