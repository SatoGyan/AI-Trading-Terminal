from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class UnderlyingSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbol: str = Field(min_length=1, max_length=40)
    last_price: float = Field(gt=0)
    open_price: float = Field(gt=0)
    high_price: float = Field(gt=0)
    low_price: float = Field(gt=0)
    volume: int = Field(default=0, ge=0)
    tick_size: float = Field(default=0.05, gt=0)
    timestamp: datetime


class OptionContract(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbol: str
    underlying: str
    instrument_token: int = Field(gt=0)
    exchange: str = "NFO"
    expiry: date
    strike: float = Field(gt=0)
    option_type: Literal["CE", "PE"]
    lot_size: int = Field(gt=0)
    tick_size: float = Field(default=0.05, gt=0)


class StrategySignal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    strategy_id: Literal["OPEN_EQUALS_LOW_HIGH"]
    underlying: str
    side: Literal["BUY_CE", "BUY_PE"]
    option: OptionContract | None = None
    underlying_price: float
    trigger_price: float
    underlying_stop_price: float = Field(
        description="Underlying spot-price stop level; not option premium."
    )
    underlying_target_price: float = Field(
        description="Underlying spot-price target level; not option premium."
    )
    reason: str
    created_at: datetime
