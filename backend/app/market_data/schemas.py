from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class MarketTick(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbol: str
    display_name: str
    last_price: float
    open_price: float
    high_price: float
    low_price: float
    previous_close: float
    change: float
    change_percent: float
    volume: int
    timestamp: datetime
    source: Literal["SIMULATED", "SHOONYA", "ZERODHA"]


class MarketDataStatus(BaseModel):
    mode: Literal["OFF", "SIMULATED", "LIVE"]
    ready: bool
    simulated: bool
    provider: str
    instrument_count: int
    last_tick_at: datetime | None = None


class MarketSnapshotResponse(BaseModel):
    source: Literal["SIMULATED", "SHOONYA", "ZERODHA", "NONE"]
    simulated: bool
    items: list[MarketTick]
