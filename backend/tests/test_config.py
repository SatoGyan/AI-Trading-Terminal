import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_live_mode_is_not_available():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, trading_mode="LIVE", live_trading_enabled=True)


def test_execution_broker_must_remain_none_until_order_execution_exists():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, default_execution_broker="ZERODHA")


def test_shoonya_is_not_a_supported_execution_broker():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, default_execution_broker="SHOONYA")
