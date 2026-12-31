from app.core.config import Settings


def test_safe_trading_defaults():
    settings = Settings(_env_file=None)
    assert settings.trading_mode == "PAPER"
    assert settings.live_trading_enabled is False
    assert settings.default_execution_broker == "NONE"
    assert set(settings.allowed_brokers) == {"SHOONYA", "ZERODHA"}
