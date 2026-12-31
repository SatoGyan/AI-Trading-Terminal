import hashlib
from datetime import UTC, datetime, time, timedelta
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import httpx
from pydantic import SecretStr

from app.brokers.base import BrokerName, BrokerSessionGrant
from app.brokers.errors import BrokerAuthenticationError, BrokerConfigurationError

ZERODHA_LOGIN_URL = "https://kite.zerodha.com/connect/login"
ZERODHA_TOKEN_URL = "https://api.kite.trade/session/token"
INDIA_TZ = ZoneInfo("Asia/Kolkata")


class ZerodhaAuthClient:
    """Kite Connect login and request-token exchange. This client cannot place orders."""

    def __init__(
        self,
        api_key: str,
        api_secret: SecretStr | str,
        timeout_seconds: float = 10.0,
    ) -> None:
        if not api_key.strip():
            raise BrokerConfigurationError("Zerodha api_key is required")
        secret = (
            api_secret.get_secret_value()
            if isinstance(api_secret, SecretStr)
            else api_secret
        )
        if not secret:
            raise BrokerConfigurationError("Zerodha api_secret is required")
        self.api_key = api_key.strip()
        self.api_secret = secret
        self.timeout_seconds = timeout_seconds

    def build_login_url(self, state: str | None = None) -> str:
        params = {"v": "3", "api_key": self.api_key}
        if state is not None:
            if not state.strip():
                raise ValueError("OAuth state cannot be empty")
            params["redirect_params"] = f"state={state}"
        return f"{ZERODHA_LOGIN_URL}?{urlencode(params)}"

    def create_checksum(self, request_token: str) -> str:
        if not request_token.strip():
            raise ValueError("Zerodha request_token cannot be empty")
        raw = f"{self.api_key}{request_token}{self.api_secret}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    @staticmethod
    def expiry_from(now: datetime | None = None) -> datetime:
        current = now or datetime.now(UTC)
        if current.tzinfo is None or current.utcoffset() is None:
            raise ValueError("now must be timezone-aware")
        login_date = current.astimezone(INDIA_TZ).date()
        expiry_date = login_date + timedelta(days=1)
        local_expiry = datetime.combine(expiry_date, time(6, 0), tzinfo=INDIA_TZ)
        return local_expiry.astimezone(UTC)

    async def exchange_request_token(
        self, request_token: str, client: httpx.AsyncClient | None = None
    ) -> BrokerSessionGrant:
        payload = {
            "api_key": self.api_key,
            "request_token": request_token,
            "checksum": self.create_checksum(request_token),
        }
        headers = {"X-Kite-Version": "3"}
        if client is None:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as owned_client:
                response = await owned_client.post(
                    ZERODHA_TOKEN_URL, data=payload, headers=headers
                )
        else:
            response = await client.post(ZERODHA_TOKEN_URL, data=payload, headers=headers)
        try:
            response.raise_for_status()
            body = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise BrokerAuthenticationError("Zerodha token exchange failed") from exc

        data = body.get("data") if isinstance(body, dict) else None
        token = data.get("access_token") if isinstance(data, dict) else None
        user_id = data.get("user_id") if isinstance(data, dict) else None
        if not isinstance(body, dict) or body.get("status") != "success":
            raise BrokerAuthenticationError("Zerodha rejected authentication")
        if (
            not isinstance(token, str)
            or not token
            or not isinstance(user_id, str)
            or not user_id
        ):
            raise BrokerAuthenticationError(
                "Zerodha response is missing session identity or token"
            )
        return BrokerSessionGrant(
            broker=BrokerName.ZERODHA,
            broker_user_id=user_id,
            account_id=user_id,
            access_token=SecretStr(token),
            expires_at=self.expiry_from(),
        )
