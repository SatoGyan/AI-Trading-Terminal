from pydantic import BaseModel, ConfigDict, Field


class RiskConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    risk_per_trade_pct: float = Field(default=0.5, gt=0, le=2)
    max_trade_risk_amount: float = Field(default=1500, gt=0)
    max_daily_loss_amount: float = Field(default=5000, gt=0)
    max_capital_allocation_pct: float = Field(default=20, gt=0, le=100)
    max_open_positions: int = Field(default=3, ge=1, le=25)
    max_trades_per_day: int = Field(default=4, ge=1, le=50)
    max_lots_per_trade: int = Field(default=5, ge=1, le=100)


class RiskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account_equity: float = Field(gt=0)
    available_capital: float = Field(gt=0)
    entry_price: float = Field(gt=0)
    stop_price: float = Field(gt=0)
    lot_size: int = Field(gt=0)
    ai_confidence: float = Field(default=0.5, ge=0, le=1)
    realized_daily_pnl: float = 0
    open_positions: int = Field(default=0, ge=0)
    trades_taken_today: int = Field(default=0, ge=0)


class RiskDecision(BaseModel):
    approved: bool
    reason: str
    lots: int = 0
    quantity: int = 0
    risk_budget: float = 0
    estimated_max_loss: float = 0
    capital_required: float = 0
    ai_allocation_multiplier: float = 1
