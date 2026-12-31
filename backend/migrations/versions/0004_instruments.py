"""Add normalized Shoonya and Zerodha instrument masters."""

from alembic import op
import sqlalchemy as sa

revision = "0004_instruments"
down_revision = "0003_paper_trades"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "instruments",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("exchange", sa.String(length=10), nullable=False),
        sa.Column("segment", sa.String(length=30), nullable=False),
        sa.Column("token", sa.BigInteger(), nullable=False),
        sa.Column("trading_symbol", sa.String(length=100), nullable=False),
        sa.Column("underlying", sa.String(length=40), nullable=False),
        sa.Column("instrument_type", sa.String(length=20), nullable=False),
        sa.Column("expiry", sa.Date(), nullable=True),
        sa.Column("strike", sa.Numeric(18, 4), nullable=True),
        sa.Column("lot_size", sa.Integer(), nullable=False),
        sa.Column("tick_size", sa.Numeric(12, 6), nullable=False),
        sa.Column("synced_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint(
            "source", "exchange", "token", name="uq_instruments_source_exchange_token"
        ),
    )
    op.create_index(
        "ix_instruments_source_underlying_type_expiry",
        "instruments",
        ["source", "underlying", "instrument_type", "expiry"],
    )
    op.create_index(
        "ix_instruments_source_trading_symbol",
        "instruments",
        ["source", "trading_symbol"],
    )


def downgrade() -> None:
    op.drop_index("ix_instruments_source_trading_symbol", table_name="instruments")
    op.drop_index("ix_instruments_source_underlying_type_expiry", table_name="instruments")
    op.drop_table("instruments")
