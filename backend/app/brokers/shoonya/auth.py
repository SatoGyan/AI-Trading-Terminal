import hashlib
import json
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import httpx
from pydantic import SecretStr

from app.brokers.base import BrokerName, BrokerSessionGrant
from app.brokers.errors import BrokerAuthenticationError, BrokerConfigurationError

SHOONYA_AUTHORIZE_URL = "https://api.shoonya.com/OAuthlogin/authorize/oauth"
SHOONYA_TOKEN_URL = "https://api.shoonya.com/NorenWClientAPI/GenAcsTok"


class ShoonyaAuthClient:
    """Shoonya interactive OAuth code exchange. This client cannot place orders."""

    def __init__(
        self,
        client_id: str,
        user_id: str,
        secret_code: SecretStr | str,
        timeout_seconds: float = 10.0,
    ) -> None:
        if not client_id.strip() or not user_id.strip():
            raise BrokerConfigurationError("Shoonya client_id and user_id are required")
        secret = (
            secret_code.get_secret_value()
            if isinstance(secret_code, SecretStr)
            else secret_code
        )
        if not secret:
            raise BrokerConfigurationError("Shoonya secret_code is required")
        self.client_id = client_id.strip()
        self.user_id = user_id.strip()
        self.secret_code = secret
        self.timeout_seconds = timeout_seconds

    def build_login_url(self, state: str | None = None) -> str:
        params = {"client_id": self.client_id}
        if state is not None:
            if not state.strip():
                raise ValueError("OAuth state cannot be empty")
            params["state"] = state
        return f"{SHOONYA_AUTHORIZE_URL}?{urlencode(params)}"

    def create_checksum(self, auth_code: str) -> str:
        if not auth_code.strip():
            raise ValueError("Shoonya authorization code cannot be empty")
        raw = f"{self.client_id}{self.secret_code}{auth_code}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    @staticmethod
    def expiry_from(now: datetime | None = None) -> datetime:
        current = now or datetime.now(UTC)
        if current.tzinfo is None or current.utcoffset() is None:
            raise ValueError("now must be timezone-aware")
        return current.astimezone(UTC) + timedelta(hours=24)

    async def exchange_auth_code(
        self, auth_code: str, client: httpx.AsyncClient | None = None
    ) -> BrokerSessionGrant:
        checksum = self.create_checksum(auth_code)
        payload = {"code": auth_code, "checksum": checksum}
        body = f"jData={json.dumps(payload, separators=(',', ':'))}"

        if client is None:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as owned_client:
                response = await owned_client.post(
                    SHOONYA_TOKEN_URL,
                    content=body,
                    headers={"Content-Type": "text/plain"},
                )
        else:
            response = await client.post(
                SHOONYA_TOKEN_URL,
                content=body,
                headers={"Content-Type": "text/plain"},
            )
        try:
            response.raise_for_status()
            data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise BrokerAuthenticationError("Shoonya token exchange failed") from exc

        if not isinstance(data, dict) or data.get("stat") != "Ok":
            message = (
                data.get("emsg", "Unknown broker authentication error")
                if isinstance(data, dict)
                else "Invalid response"
            )
            raise BrokerAuthenticationError(f"Shoonya rejected authentication: {message}")
        if data.get("uid") != self.user_id:
            raise BrokerAuthenticationError(
                "Shoonya response user ID did not match configured account"
            )
        token = data.get("susertoken")
        if not isinstance(token, str) or not token:
            raise BrokerAuthenticationError("Shoonya response did not contain an access token")
        return BrokerSessionGrant(
            broker=BrokerName.SHOONYA,
            broker_user_id=self.user_id,
            account_id=str(data.get("actid") or self.user_id),
            access_token=SecretStr(token),
            expires_at=self.expiry_from(),
        )
