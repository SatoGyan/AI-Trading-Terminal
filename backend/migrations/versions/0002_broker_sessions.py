"""Create encrypted broker sessions and one-time OAuth state records."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0002_broker_sessions"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "broker_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("broker", sa.String(length=20), nullable=False),
        sa.Column("broker_user_id", sa.String(length=100), nullable=False),
        sa.Column("account_id", sa.String(length=100), nullable=True),
        sa.Column("encrypted_access_token", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="ACTIVE", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "broker IN ('SHOONYA', 'ZERODHA')",
            name="ck_broker_sessions_broker",
        ),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'EXPIRED', 'REVOKED')",
            name="ck_broker_sessions_status",
        ),
    )
    op.create_index(
        "ix_broker_sessions_expires_at", "broker_sessions", ["expires_at"]
    )
    op.create_index(
        "uq_broker_sessions_one_active_per_broker_user",
        "broker_sessions",
        ["broker", "broker_user_id"],
        unique=True,
        postgresql_where=sa.text("status = 'ACTIVE'"),
    )

    op.create_table(
        "oauth_login_states",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("broker", sa.String(length=20), nullable=False),
        sa.Column("state_digest", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "broker IN ('SHOONYA', 'ZERODHA')",
            name="ck_oauth_login_states_broker",
        ),
    )
    op.create_index(
        "ix_oauth_login_states_expires_at", "oauth_login_states", ["expires_at"]
    )
    op.create_index(
        "uq_oauth_login_states_state_digest",
        "oauth_login_states",
        ["state_digest"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("uq_oauth_login_states_state_digest", table_name="oauth_login_states")
    op.drop_index("ix_oauth_login_states_expires_at", table_name="oauth_login_states")
    op.drop_table("oauth_login_states")
    op.drop_index(
        "uq_broker_sessions_one_active_per_broker_user",
        table_name="broker_sessions",
    )
    op.drop_index("ix_broker_sessions_expires_at", table_name="broker_sessions")
    op.drop_table("broker_sessions")
