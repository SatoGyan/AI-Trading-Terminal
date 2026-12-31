from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env",),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "AI Trading Terminal"
    app_env: Literal["development", "test", "staging", "production"] = "development"
    api_prefix: str = "/api"
    timezone: str = "Asia/Kolkata"
    log_level: str = "INFO"

    database_url: str = (
        "postgresql+asyncpg://ai_trading:local_dev_only_change_me"
        "@localhost:5432/ai_trading_terminal"
    )
    redis_url: str = "redis://localhost:6379/0"

    trading_mode: Literal["PAPER", "LIVE"] = "PAPER"
    live_trading_enabled: bool = False
    market_data_mode: Literal["OFF", "SIMULATED"] = "OFF"
    paper_starting_capital: float = Field(default=100000, gt=0)
    paper_risk_per_trade_pct: float = Field(default=0.5, gt=0, le=2)
    paper_max_trade_risk_amount: float = Field(default=1000, gt=0)
    paper_max_daily_loss_amount: float = Field(default=5000, gt=0)
    paper_max_capital_allocation_pct: float = Field(default=30, gt=0, le=100)
    paper_max_open_positions: int = Field(default=3, ge=1, le=25)
    paper_max_trades_per_day: int = Field(default=4, ge=1, le=50)
    paper_max_lots_per_trade: int = Field(default=5, ge=1, le=100)
    # Automatic paper entries use option-premium exits, not underlying index points.
    paper_option_stop_loss_pct: float = Field(default=20, gt=0, le=90)
    paper_option_target_pct: float = Field(default=40, gt=0, le=500)
    strategy_scan_interval_seconds: float = Field(default=2.0, ge=1, le=30)
    admin_api_token: SecretStr | None = None
    broker_token_encryption_key: SecretStr | None = None
    default_execution_broker: Literal["NONE", "SHOONYA", "ZERODHA"] = "NONE"
    allowed_brokers: list[str] = Field(default_factory=lambda: ["SHOONYA", "ZERODHA"])
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    openai_api_key: SecretStr | None = None
    openai_model: str | None = None
    shoonya_client_id: str | None = None
    shoonya_user_id: str | None = None
    shoonya_secret_code: SecretStr | None = None
    zerodha_api_key: str | None = None
    zerodha_api_secret: SecretStr | None = None

    @field_validator("allowed_brokers", mode="before")
    @classmethod
    def parse_brokers(cls, value):
        if isinstance(value, str):
            return [item.strip().upper() for item in value.split(",") if item.strip()]
        return value

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_origins(cls, value):
        if isinstance(value, str) and not value.lstrip().startswith("["):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @model_validator(mode="after")
    def enforce_safe_trading_defaults(self):
        if self.trading_mode != "PAPER" or self.live_trading_enabled:
            raise ValueError(
                "Live trading is unavailable until later implementation phases; "
                "use PAPER with LIVE_TRADING_ENABLED=false"
            )
        if (
            self.default_execution_broker != "NONE"
            and self.default_execution_broker not in self.allowed_brokers
        ):
            raise ValueError(
                "DEFAULT_EXECUTION_BROKER must be included in ALLOWED_BROKERS"
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
