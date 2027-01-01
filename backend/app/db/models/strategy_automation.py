from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class StrategyAutomationState(Base):
    __tablename__ = "strategy_automation_state"

    # This table intentionally holds one durable global automation row (id=1).
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="DISABLED", server_default="DISABLED"
    )
    last_scan_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_signal_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_error: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_scan_reason: Mapped[str] = mapped_column(
        String(100), nullable=False, default="WAITING_FOR_LIVE_FEED",
        server_default="WAITING_FOR_LIVE_FEED",
    )
    fno_universe_size: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    fresh_fno_ticks: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    top_gainers: Mapped[list[dict]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    top_losers: Mapped[list[dict]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    signals_created: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    paper_trades_opened: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
        onupdate=func.now(), nullable=False
    )
