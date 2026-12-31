"""Add durable strategy automation state and signal journal."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0006_strategy_automation"
down_revision = "0005_underlying_length"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "strategy_automation_state",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("status", sa.String(length=40), nullable=False, server_default="DISABLED"),
        sa.Column("last_scan_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_signal_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(length=255), nullable=True),
        sa.Column("signals_created", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("paper_trades_opened", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("id = 1", name="ck_strategy_automation_singleton"),
    )
    op.create_table(
        "strategy_signals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("signal_key", sa.String(length=120), nullable=False),
        sa.Column("strategy_id", sa.String(length=80), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("underlying", sa.String(length=40), nullable=False),
        sa.Column("session_date", sa.Date(), nullable=False),
        sa.Column("side", sa.String(length=10), nullable=False),
        sa.Column("reason", sa.String(length=80), nullable=False),
        sa.Column("underlying_price", sa.Numeric(18, 4), nullable=False),
        sa.Column("underlying_stop_price", sa.Numeric(18, 4), nullable=False),
        sa.Column("underlying_target_price", sa.Numeric(18, 4), nullable=False),
        sa.Column("option_symbol", sa.String(length=100), nullable=False),
        sa.Column("option_feed_symbol", sa.String(length=100), nullable=False),
        sa.Column("option_instrument_token", sa.BigInteger(), nullable=False),
        sa.Column("option_exchange", sa.String(length=10), nullable=False),
        sa.Column("option_expiry", sa.Date(), nullable=False),
        sa.Column("option_strike", sa.Numeric(18, 4), nullable=False),
        sa.Column("option_lot_size", sa.Integer(), nullable=False),
        sa.Column("option_tick_size", sa.Numeric(12, 6), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="WAITING_OPTION_TICK"),
        sa.Column("option_entry_price", sa.Numeric(18, 4), nullable=True),
        sa.Column("option_stop_loss", sa.Numeric(18, 4), nullable=True),
        sa.Column("option_target_price", sa.Numeric(18, 4), nullable=True),
        sa.Column("risk_reason", sa.String(length=100), nullable=True),
        sa.Column("paper_trade_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["paper_trade_id"], ["paper_trades.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("signal_key", name="uq_strategy_signals_signal_key"),
        sa.UniqueConstraint(
            "strategy_id", "source", "underlying", "session_date",
            name="uq_strategy_signals_daily_underlying",
        ),
        sa.CheckConstraint("side IN ('BUY_CE', 'BUY_PE')", name="ck_strategy_signals_side"),
        sa.CheckConstraint(
            "status IN ('WAITING_OPTION_TICK', 'PAPER_OPENED', 'REJECTED')",
            name="ck_strategy_signals_status",
        ),
    )
    op.create_index(
        "ix_strategy_signals_date_status", "strategy_signals", ["session_date", "status"]
    )
    op.create_index(
        "ix_strategy_signals_source_underlying",
        "strategy_signals", ["source", "underlying"],
    )


def downgrade() -> None:
    op.drop_index("ix_strategy_signals_source_underlying", table_name="strategy_signals")
    op.drop_index("ix_strategy_signals_date_status", table_name="strategy_signals")
    op.drop_table("strategy_signals")
    op.drop_table("strategy_automation_state")
