from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class InstrumentSearchItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    source: Literal["SHOONYA", "ZERODHA"]
    exchange: str
    segment: str
    token: int
    trading_symbol: str
    underlying: str
    instrument_type: str
    expiry: date | None
    strike: Decimal | None
    lot_size: int
    tick_size: Decimal
    synced_at: datetime


class InstrumentSearchResponse(BaseModel):
    items: list[InstrumentSearchItem]
    total: int


class InstrumentSyncResponse(BaseModel):
    source: str
    instrument_count: int
    exchange_count: int
    exchanges: str
