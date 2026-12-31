import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_live_mode_is_not_available_in_phase_one():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, trading_mode="LIVE", live_trading_enabled=True)


def test_default_broker_must_be_allowed():
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            default_execution_broker="ZERODHA",
            allowed_brokers=["SHOONYA"],
        )
