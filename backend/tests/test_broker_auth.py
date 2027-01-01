import hashlib
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from app.brokers.base import BrokerName
from app.brokers.zerodha.auth import ZERODHA_TOKEN_URL, ZerodhaAuthClient
from app.brokers.oauth_state import generate_oauth_state, verify_oauth_state


def test_zerodha_login_url_and_checksum():
    auth = ZerodhaAuthClient("api-key", "api-secret")
    query = parse_qs(urlparse(auth.build_login_url("state-456")).query)
    assert query == {
        "v": ["3"],
        "api_key": ["api-key"],
        "redirect_params": ["state=state-456"],
    }
    expected = hashlib.sha256(b"api-keyrequest-tokenapi-secret").hexdigest()
    assert auth.create_checksum("request-token") == expected


def test_zerodha_token_expires_at_next_6am_ist():
    login_time = datetime(2026, 12, 31, 12, 0, tzinfo=UTC)
    assert ZerodhaAuthClient.expiry_from(login_time) == datetime(
        2027, 1, 1, 0, 30, tzinfo=UTC
    )


@pytest.mark.asyncio
async def test_zerodha_exchange_returns_secret_session_grant():
    auth = ZerodhaAuthClient("api-key", "api-secret")

    async def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == ZERODHA_TOKEN_URL
        payload = parse_qs(request.content.decode())
        assert payload["api_key"] == ["api-key"]
        assert payload["request_token"] == ["one-time-token"]
        assert payload["checksum"] == [auth.create_checksum("one-time-token")]
        assert request.headers["X-Kite-Version"] == "3"
        return httpx.Response(
            200,
            json={
                "status": "success",
                "data": {"user_id": "AB1234", "access_token": "kite-token"},
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        grant = await auth.exchange_request_token("one-time-token", client)

    assert grant.broker == BrokerName.ZERODHA
    assert grant.broker_user_id == "AB1234"
    assert grant.access_token.get_secret_value() == "kite-token"


def test_oauth_state_is_random_and_must_match():
    state = generate_oauth_state()
    assert len(state) >= 40
    assert verify_oauth_state(state, state)
    assert not verify_oauth_state(state, "wrong-state")
    assert not verify_oauth_state(state, None)


def test_zerodha_auth_client_rejects_empty_request_token():
    with pytest.raises(ValueError):
        ZerodhaAuthClient("key", "secret").create_checksum("")
