import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Index, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class OAuthLoginState(Base):
    __tablename__ = "oauth_login_states"
    __table_args__ = (
        CheckConstraint(
            "broker IN ('SHOONYA', 'ZERODHA')",
            name="ck_oauth_login_states_broker",
        ),
        Index("ix_oauth_login_states_expires_at", "expires_at"),
        Index("uq_oauth_login_states_state_digest", "state_digest", unique=True),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    broker: Mapped[str] = mapped_column(String(20), nullable=False)
    state_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
