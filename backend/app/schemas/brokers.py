from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


BrokerCode = Literal["shoonya", "zerodha"]


class BrokerLoginStart(BaseModel):
    authorization_url: str
    state: str = Field(min_length=40)
    expires_in: int


class BrokerCallbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    state: str = Field(min_length=40, max_length=200)
    code: str | None = None
    request_token: str | None = None

    @model_validator(mode="after")
    def exactly_one_auth_code(self):
        supplied = [value for value in (self.code, self.request_token) if value]
        if len(supplied) != 1:
            raise ValueError("Exactly one of code or request_token is required")
        return self


class BrokerCallbackResult(BaseModel):
    broker: Literal["SHOONYA", "ZERODHA"]
    connected: bool
    broker_user_id: str
    account_id: str | None
    expires_at: str


class BrokerConnectionStatus(BaseModel):
    broker: Literal["SHOONYA", "ZERODHA"]
    configured: bool
    connected: bool
    session_status: Literal["NOT_CONFIGURED", "NOT_CONNECTED", "ACTIVE", "EXPIRED"]
    account_id: str | None = None
    broker_user_id: str | None = None
    expires_at: str | None = None
    selected_for_execution: bool = False


class BrokerStatusResponse(BaseModel):
    execution_broker: Literal["NONE", "SHOONYA", "ZERODHA"]
    trading_mode: Literal["PAPER", "LIVE"]
    live_trading_enabled: bool
    brokers: list[BrokerConnectionStatus]
