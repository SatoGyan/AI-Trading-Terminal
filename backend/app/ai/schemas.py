from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.market_data.schemas import MarketTick
from app.strategies.schemas import StrategySignal


class AIAdvisoryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    signal: StrategySignal
    market_context: list[MarketTick] = Field(default_factory=list, max_length=25)


class AIAdvisoryResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verdict: Literal["SUPPORTS", "CAUTION", "NO_OPINION"]
    confidence: float = Field(ge=0, le=1)
    rationale: list[str] = Field(min_length=1, max_length=4)
    risk_flags: list[str] = Field(default_factory=list, max_length=6)
    advisory_only: Literal[True] = True


class AIAdvisoryResponse(AIAdvisoryResult):
    model: str
