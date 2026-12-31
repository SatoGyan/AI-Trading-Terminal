from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.risk.schemas import RiskDecision


class PaperTradeOpenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: Literal["SHOONYA", "ZERODHA", "SIMULATED"]
    symbol: str = Field(min_length=1, max_length=100)
    underlying: str = Field(min_length=1, max_length=40)
    instrument_token: int | None = Field(default=None, gt=0)
    strategy_id: str = Field(default="MANUAL", min_length=1, max_length=80)
    side: Literal["BUY_CE", "BUY_PE"]
    entry_price: Decimal = Field(gt=0)
    stop_loss: Decimal = Field(gt=0)
    target_price: Decimal = Field(gt=0)
    lot_size: int = Field(gt=0, le=100000)
    ai_confidence: float = Field(default=0.5, ge=0, le=1)
    signal_key: str | None = Field(default=None, min_length=1, max_length=120)

    @field_validator("symbol", "underlying", "strategy_id")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Value cannot be blank")
        return cleaned

    @field_validator("signal_key")
    @classmethod
    def strip_signal_key(cls, value: str | None) -> str | None:
        return value.strip() if value else None

    @model_validator(mode="after")
    def validate_premium_levels(self):
        if not self.stop_loss < self.entry_price < self.target_price:
            raise ValueError(
                "For long option buying, require stop_loss < entry_price < target_price"
            )
        return self


class PaperTradeCloseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    exit_price: Decimal = Field(gt=0)
    reason: Literal["MANUAL", "RISK_EXIT"] = "MANUAL"


class PaperTradeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    trade_date: date
    mode: Literal["PAPER"]
    source: str
    symbol: str
    underlying: str
    instrument_token: int | None
    strategy_id: str
    side: str
    entry_price: Decimal
    current_price: Decimal
    stop_loss: Decimal
    target_price: Decimal
    lot_size: int
    lots: int
    quantity: int
    risk_budget: Decimal
    estimated_max_loss: Decimal
    capital_required: Decimal
    unrealized_pnl: Decimal
    realized_pnl: Decimal
    status: Literal["OPEN", "CLOSED"]
    exit_price: Decimal | None
    exit_reason: str | None
    signal_key: str | None
    created_at: datetime
    updated_at: datetime
    closed_at: datetime | None


class PaperTradeOpenResponse(BaseModel):
    accepted: bool
    decision: RiskDecision
    trade: PaperTradeResponse | None = None


class PaperTradeListResponse(BaseModel):
    mode: Literal["PAPER"] = "PAPER"
    items: list[PaperTradeResponse]


class PaperAccountSummary(BaseModel):
    mode: Literal["PAPER"] = "PAPER"
    starting_capital: Decimal
    account_equity: Decimal
    available_capital: Decimal
    reserved_capital: Decimal
    realized_pnl: Decimal
    unrealized_pnl: Decimal
    daily_net_pnl: Decimal
    open_positions: int
    trades_taken_today: int
    max_trades_per_day: int
    max_daily_loss: Decimal
