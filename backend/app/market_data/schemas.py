from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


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
    connection_state: Literal[
        "DISCONNECTED",
        "CONNECTING",
        "CONNECTED",
        "STREAMING",
        "STALE",
        "ERROR",
    ]


class MarketSnapshotResponse(BaseModel):
    source: Literal["SIMULATED", "SHOONYA", "ZERODHA", "NONE"]
    simulated: bool
    items: list[MarketTick]


class ShoonyaMarketConnectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subscriptions: list[str] = Field(min_length=1, max_length=250)

    @field_validator("subscriptions")
    @classmethod
    def validate_subscriptions(cls, values: list[str]) -> list[str]:
        normalized = list(dict.fromkeys(item.strip() for item in values))
        if any(not item or "|" not in item for item in normalized):
            raise ValueError("Shoonya subscriptions must be EXCHANGE|TOKEN")
        if len(normalized) != len(values):
            raise ValueError("Duplicate Shoonya subscriptions are not allowed")
        return normalized


class ZerodhaMarketConnectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token_symbols: dict[int, str] = Field(min_length=1, max_length=3000)

    @field_validator("token_symbols")
    @classmethod
    def validate_tokens(cls, values: dict[int, str]) -> dict[int, str]:
        if any(token <= 0 or not symbol.strip() for token, symbol in values.items()):
            raise ValueError("Kite instrument tokens must be positive and mapped to symbols")
        return values
