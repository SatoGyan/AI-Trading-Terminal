import pytest
from pydantic import ValidationError

from app.schemas.brokers import BrokerCallbackRequest, BrokerLoginStart


def test_callback_accepts_zerodha_request_token():
    payload = BrokerCallbackRequest(state="s" * 43, request_token="request-token")
    assert payload.request_token == "request-token"


@pytest.mark.parametrize(
    "payload",
    [
        {"state": "s" * 43},
        {"state": "s" * 43, "request_token": ""},
        {"state": "short", "request_token": "request"},
        {"state": "s" * 43, "request_token": "request", "code": "unsupported"},
    ],
)
def test_callback_rejects_invalid_or_ambiguous_payload(payload):
    with pytest.raises(ValidationError):
        BrokerCallbackRequest.model_validate(payload)


def test_login_response_requires_long_random_state():
    with pytest.raises(ValidationError):
        BrokerLoginStart(
            authorization_url="https://kite.trade/connect/login",
            state="short",
            expires_in=600,
        )
