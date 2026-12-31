from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Instrument(Base):
    __tablename__ = "instruments"
    __table_args__ = (
        UniqueConstraint(
            "source",
            "exchange",
            "token",
            name="uq_instruments_source_exchange_token",
        ),
        Index(
            "ix_instruments_source_underlying_type_expiry",
            "source",
            "underlying",
            "instrument_type",
            "expiry",
        ),
        Index(
            "ix_instruments_source_trading_symbol",
            "source",
            "trading_symbol",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    exchange: Mapped[str] = mapped_column(String(10), nullable=False)
    segment: Mapped[str] = mapped_column(String(30), nullable=False)
    token: Mapped[int] = mapped_column(BigInteger, nullable=False)
    trading_symbol: Mapped[str] = mapped_column(String(100), nullable=False)
    # Provider master "name" fields can contain long company/underlying labels.
    underlying: Mapped[str] = mapped_column(String(255), nullable=False)
    instrument_type: Mapped[str] = mapped_column(String(20), nullable=False)
    expiry: Mapped[date | None] = mapped_column(Date, nullable=True)
    strike: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    lot_size: Mapped[int] = mapped_column(Integer, nullable=False)
    tick_size: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False)
    synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
