import pytest
from pydantic import ValidationError

from app.schemas.brokers import BrokerCallbackRequest, BrokerLoginStart


def test_callback_accepts_shoonya_authorization_code():
    payload = BrokerCallbackRequest(state="s" * 43, code="one-time-code")
    assert payload.code == "one-time-code"
    assert payload.request_token is None


def test_callback_accepts_zerodha_request_token():
    payload = BrokerCallbackRequest(state="s" * 43, request_token="request-token")
    assert payload.request_token == "request-token"
    assert payload.code is None


@pytest.mark.parametrize(
    "payload",
    [
        {"state": "s" * 43},
        {"state": "s" * 43, "code": "code", "request_token": "request"},
        {"state": "short", "code": "code"},
        {"state": "s" * 43, "code": "code", "unexpected": "field"},
    ],
)
def test_callback_rejects_invalid_or_ambiguous_payload(payload):
    with pytest.raises(ValidationError):
        BrokerCallbackRequest.model_validate(payload)


def test_login_response_requires_long_random_state():
    with pytest.raises(ValidationError):
        BrokerLoginStart(
            authorization_url="https://broker.example/login",
            state="short",
            expires_in=600,
        )
