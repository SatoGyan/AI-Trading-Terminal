import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class PaperTrade(Base):
    __tablename__ = "paper_trades"
    __table_args__ = (
        CheckConstraint("mode = 'PAPER'", name="ck_paper_trades_mode"),
        CheckConstraint(
            "side IN ('BUY_CE', 'BUY_PE')",
            name="ck_paper_trades_side",
        ),
        CheckConstraint(
            "status IN ('OPEN', 'CLOSED')",
            name="ck_paper_trades_status",
        ),
        CheckConstraint("entry_price > 0", name="ck_paper_trades_entry_positive"),
        CheckConstraint("stop_loss > 0", name="ck_paper_trades_stop_positive"),
        CheckConstraint("target_price > entry_price", name="ck_paper_trades_target_above_entry"),
        CheckConstraint("quantity = lot_size * lots", name="ck_paper_trades_quantity_lots"),
        Index("ix_paper_trades_date_status", "trade_date", "status"),
        Index("ix_paper_trades_symbol_status", "symbol", "status"),
        UniqueConstraint("signal_key", name="uq_paper_trades_signal_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    trade_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    mode: Mapped[str] = mapped_column(String(10), nullable=False, default="PAPER")
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    symbol: Mapped[str] = mapped_column(String(100), nullable=False)
    underlying: Mapped[str] = mapped_column(String(40), nullable=False)
    instrument_token: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    strategy_id: Mapped[str] = mapped_column(String(80), nullable=False, default="MANUAL")
    side: Mapped[str] = mapped_column(String(10), nullable=False)
    entry_price: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    current_price: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    stop_loss: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    target_price: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    lot_size: Mapped[int] = mapped_column(Integer, nullable=False)
    lots: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    risk_budget: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    estimated_max_loss: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    capital_required: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    unrealized_pnl: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0")
    )
    realized_pnl: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0")
    )
    status: Mapped[str] = mapped_column(
        String(10), nullable=False, default="OPEN", server_default="OPEN"
    )
    exit_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    exit_reason: Mapped[str | None] = mapped_column(String(30), nullable=True)
    signal_key: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
