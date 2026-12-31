"""Create persistent PAPER trading journal and P&L fields."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0003_paper_trades"
down_revision = "0002_broker_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "paper_trades",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("mode", sa.String(length=10), nullable=False, server_default="PAPER"),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("symbol", sa.String(length=100), nullable=False),
        sa.Column("underlying", sa.String(length=40), nullable=False),
        sa.Column("instrument_token", sa.BigInteger(), nullable=True),
        sa.Column("strategy_id", sa.String(length=80), nullable=False, server_default="MANUAL"),
        sa.Column("side", sa.String(length=10), nullable=False),
        sa.Column("entry_price", sa.Numeric(18, 4), nullable=False),
        sa.Column("current_price", sa.Numeric(18, 4), nullable=False),
        sa.Column("stop_loss", sa.Numeric(18, 4), nullable=False),
        sa.Column("target_price", sa.Numeric(18, 4), nullable=False),
        sa.Column("lot_size", sa.Integer(), nullable=False),
        sa.Column("lots", sa.Integer(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("risk_budget", sa.Numeric(18, 2), nullable=False),
        sa.Column("estimated_max_loss", sa.Numeric(18, 2), nullable=False),
        sa.Column("capital_required", sa.Numeric(18, 2), nullable=False),
        sa.Column("unrealized_pnl", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("realized_pnl", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("status", sa.String(10), nullable=False, server_default="OPEN"),
        sa.Column("exit_price", sa.Numeric(18, 4), nullable=True),
        sa.Column("exit_reason", sa.String(30), nullable=True),
        sa.Column("signal_key", sa.String(120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("mode = 'PAPER'", name="ck_paper_trades_mode"),
        sa.CheckConstraint("side IN ('BUY_CE', 'BUY_PE')", name="ck_paper_trades_side"),
        sa.CheckConstraint("status IN ('OPEN', 'CLOSED')", name="ck_paper_trades_status"),
        sa.CheckConstraint("entry_price > 0", name="ck_paper_trades_entry_positive"),
        sa.CheckConstraint("stop_loss > 0", name="ck_paper_trades_stop_positive"),
        sa.CheckConstraint("target_price > entry_price", name="ck_paper_trades_target_above_entry"),
        sa.CheckConstraint("quantity = lot_size * lots", name="ck_paper_trades_quantity_lots"),
        sa.UniqueConstraint("signal_key", name="uq_paper_trades_signal_key"),
    )
    op.create_index("ix_paper_trades_trade_date", "paper_trades", ["trade_date"])
    op.create_index("ix_paper_trades_date_status", "paper_trades", ["trade_date", "status"])
    op.create_index("ix_paper_trades_symbol_status", "paper_trades", ["symbol", "status"])


def downgrade() -> None:
    op.drop_index("ix_paper_trades_symbol_status", table_name="paper_trades")
    op.drop_index("ix_paper_trades_date_status", table_name="paper_trades")
    op.drop_index("ix_paper_trades_trade_date", table_name="paper_trades")
    op.drop_table("paper_trades")
