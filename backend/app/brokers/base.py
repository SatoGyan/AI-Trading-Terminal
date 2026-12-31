from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from pydantic import SecretStr


class BrokerName(StrEnum):
    SHOONYA = "SHOONYA"
    ZERODHA = "ZERODHA"


@dataclass(frozen=True, slots=True)
class BrokerSessionGrant:
    broker: BrokerName
    broker_user_id: str
    access_token: SecretStr
    expires_at: datetime
    account_id: str | None = None

    def __post_init__(self) -> None:
        if not self.broker_user_id.strip():
            raise ValueError("Broker user ID cannot be empty")
        if not self.access_token.get_secret_value():
            raise ValueError("Broker access token cannot be empty")
        if self.expires_at.tzinfo is None or self.expires_at.utcoffset() is None:
            raise ValueError("Broker session expiry must be timezone-aware")
