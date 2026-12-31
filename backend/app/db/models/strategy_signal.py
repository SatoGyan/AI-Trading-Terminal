import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class StrategySignalRecord(Base):
    __tablename__ = "strategy_signals"
    __table_args__ = (
        UniqueConstraint("signal_key", name="uq_strategy_signals_signal_key"),
        UniqueConstraint(
            "strategy_id", "source", "underlying", "session_date",
            name="uq_strategy_signals_daily_underlying",
        ),
        CheckConstraint(
            "side IN ('BUY_CE', 'BUY_PE')",
            name="ck_strategy_signals_side",
        ),
        CheckConstraint(
            "status IN ('WAITING_OPTION_TICK', 'PAPER_OPENED', 'REJECTED')",
            name="ck_strategy_signals_status",
        ),
        Index("ix_strategy_signals_date_status", "session_date", "status"),
        Index("ix_strategy_signals_source_underlying", "source", "underlying"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    signal_key: Mapped[str] = mapped_column(String(120), nullable=False)
    strategy_id: Mapped[str] = mapped_column(String(80), nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    underlying: Mapped[str] = mapped_column(String(40), nullable=False)
    session_date: Mapped[date] = mapped_column(Date, nullable=False)
    side: Mapped[str] = mapped_column(String(10), nullable=False)
    reason: Mapped[str] = mapped_column(String(80), nullable=False)
    underlying_price: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    underlying_stop_price: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    underlying_target_price: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    option_symbol: Mapped[str] = mapped_column(String(100), nullable=False)
    option_feed_symbol: Mapped[str] = mapped_column(String(100), nullable=False)
    option_instrument_token: Mapped[int] = mapped_column(BigInteger, nullable=False)
    option_exchange: Mapped[str] = mapped_column(String(10), nullable=False)
    option_expiry: Mapped[date] = mapped_column(Date, nullable=False)
    option_strike: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    option_lot_size: Mapped[int] = mapped_column(Integer, nullable=False)
    option_tick_size: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False)
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="WAITING_OPTION_TICK",
        server_default="WAITING_OPTION_TICK",
    )
    option_entry_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    option_stop_loss: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    option_target_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    risk_reason: Mapped[str | None] = mapped_column(String(100), nullable=True)
    paper_trade_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("paper_trades.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
        onupdate=func.now(), nullable=False
    )
