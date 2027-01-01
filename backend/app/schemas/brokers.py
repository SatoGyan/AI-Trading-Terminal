from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class BrokerLoginStart(BaseModel):
    authorization_url: str
    state: str = Field(min_length=40)
    expires_in: int


class BrokerCallbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    state: str = Field(min_length=40, max_length=200)
    request_token: str = Field(min_length=1)


class BrokerCallbackResult(BaseModel):
    broker: Literal["ZERODHA"]
    connected: bool
    broker_user_id: str
    account_id: str | None
    expires_at: str


class BrokerConnectionStatus(BaseModel):
    broker: Literal["ZERODHA"]
    configured: bool
    connected: bool
    session_status: Literal["NOT_CONFIGURED", "NOT_CONNECTED", "ACTIVE", "EXPIRED"]
    account_id: str | None = None
    broker_user_id: str | None = None
    expires_at: str | None = None
    selected_for_execution: bool = False


class BrokerStatusResponse(BaseModel):
    execution_broker: Literal["NONE", "ZERODHA"]
    trading_mode: Literal["PAPER", "LIVE"]
    live_trading_enabled: bool
    brokers: list[BrokerConnectionStatus]
