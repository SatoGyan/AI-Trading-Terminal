"""Expand underlying labels for complete broker instrument masters."""

from alembic import op
import sqlalchemy as sa

revision = "0005_underlying_length"
down_revision = "0004_instruments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "instruments",
        "underlying",
        existing_type=sa.String(length=40),
        type_=sa.String(length=255),
        existing_nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        "instruments",
        "underlying",
        existing_type=sa.String(length=255),
        type_=sa.String(length=40),
        existing_nullable=False,
    )
