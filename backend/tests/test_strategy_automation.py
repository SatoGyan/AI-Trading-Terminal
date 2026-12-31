from datetime import UTC, datetime
from decimal import Decimal

from app.market_data.schemas import MarketTick
from app.strategies.automation import (
    _round_to_tick,
    india_session_date,
    is_market_session_open,
    normalize_underlying,
)


def _tick(symbol: str, display_name: str | None = None) -> MarketTick:
    return MarketTick(
        symbol=symbol,
        display_name=display_name or symbol,
        last_price=25000,
        open_price=24900,
        high_price=25100,
        low_price=24800,
        previous_close=24950,
        change=50,
        change_percent=0.2,
        volume=1000,
        timestamp=datetime(2026, 12, 28, 4, 0, tzinfo=UTC),
        source="ZERODHA",
    )


def test_session_date_uses_ist_not_utc_calendar_date():
    moment = datetime(2026, 12, 30, 20, 0, tzinfo=UTC)
    assert india_session_date(moment).isoformat() == "2026-12-31"


def test_market_session_window_is_weekday_0915_to_before_1530_ist():
    before_open = datetime(2026, 12, 28, 3, 44, 59, tzinfo=UTC)
    at_open = datetime(2026, 12, 28, 3, 45, tzinfo=UTC)
    before_close = datetime(2026, 12, 28, 9, 59, 59, tzinfo=UTC)
    at_close = datetime(2026, 12, 28, 10, 0, tzinfo=UTC)
    saturday = datetime(2026, 12, 26, 4, 0, tzinfo=UTC)

    assert not is_market_session_open(before_open)
    assert is_market_session_open(at_open)
    assert is_market_session_open(before_close)
    assert not is_market_session_open(at_close)
    assert not is_market_session_open(saturday)


def test_normalize_underlying_recognizes_kite_index_labels_only():
    assert normalize_underlying(_tick("NIFTY 50")) == "NIFTY"
    assert normalize_underlying(_tick("NIFTY BANK")) == "BANKNIFTY"
    assert normalize_underlying(_tick("BANKNIFTY")) == "BANKNIFTY"
    assert normalize_underlying(_tick("NIFTY2710523350CE")) is None
    assert normalize_underlying(_tick("BANKNIFTY27JAN26000CE")) is None


def test_option_exit_prices_round_to_contract_tick_size():
    assert _round_to_tick(Decimal("80.123"), Decimal("0.05")) == Decimal("80.10")
    assert _round_to_tick(Decimal("140.128"), Decimal("0.05")) == Decimal("140.15")
