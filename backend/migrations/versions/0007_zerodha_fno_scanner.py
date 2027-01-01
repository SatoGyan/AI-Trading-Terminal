"""Restrict broker integrations to Zerodha and persist F&O scanner diagnostics."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0007_zerodha_fno_scanner"
down_revision = "0006_strategy_automation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Close any legacy provider PAPER positions at their last recorded paper
    # mark so they do not remain orphaned after that provider is removed.
    op.execute(
        """
        UPDATE paper_trades
        SET status = 'CLOSED',
            exit_price = current_price,
            exit_reason = 'PROVIDER_REMOVED',
            realized_pnl = unrealized_pnl,
            unrealized_pnl = 0,
            closed_at = now(),
            updated_at = now()
        WHERE source = 'SHOONYA' AND status = 'OPEN'
        """
    )
    # Remove old broker sessions and instrument rows. Closed PAPER history remains.
    op.execute("DELETE FROM oauth_login_states WHERE broker = 'SHOONYA'")
    op.execute("DELETE FROM broker_sessions WHERE broker = 'SHOONYA'")
    op.execute("DELETE FROM instruments WHERE source = 'SHOONYA'")

    op.drop_constraint(
        "ck_broker_sessions_broker", "broker_sessions", type_="check"
    )
    op.create_check_constraint(
        "ck_broker_sessions_broker",
        "broker_sessions",
        "broker = 'ZERODHA'",
    )
    op.drop_constraint(
        "ck_oauth_login_states_broker", "oauth_login_states", type_="check"
    )
    op.create_check_constraint(
        "ck_oauth_login_states_broker",
        "oauth_login_states",
        "broker = 'ZERODHA'",
    )

    op.add_column(
        "strategy_automation_state",
        sa.Column(
            "last_scan_reason",
            sa.String(length=100),
            nullable=False,
            server_default="WAITING_FOR_LIVE_FEED",
        ),
    )
    op.add_column(
        "strategy_automation_state",
        sa.Column("fno_universe_size", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "strategy_automation_state",
        sa.Column("fresh_fno_ticks", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "strategy_automation_state",
        sa.Column(
            "top_gainers",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "strategy_automation_state",
        sa.Column(
            "top_losers",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )


def downgrade() -> None:
    op.drop_column("strategy_automation_state", "top_losers")
    op.drop_column("strategy_automation_state", "top_gainers")
    op.drop_column("strategy_automation_state", "fresh_fno_ticks")
    op.drop_column("strategy_automation_state", "fno_universe_size")
    op.drop_column("strategy_automation_state", "last_scan_reason")

    op.drop_constraint(
        "ck_oauth_login_states_broker", "oauth_login_states", type_="check"
    )
    op.create_check_constraint(
        "ck_oauth_login_states_broker",
        "oauth_login_states",
        "broker IN ('SHOONYA', 'ZERODHA')",
    )
    op.drop_constraint(
        "ck_broker_sessions_broker", "broker_sessions", type_="check"
    )
    op.create_check_constraint(
        "ck_broker_sessions_broker",
        "broker_sessions",
        "broker IN ('SHOONYA', 'ZERODHA')",
    )
