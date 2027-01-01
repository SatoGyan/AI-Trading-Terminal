from datetime import UTC, datetime
from decimal import Decimal

from app.market_data.schemas import MarketTick
from app.strategies.automation import (
    _round_to_tick,
    india_session_date,
    is_market_session_open,
    normalize_underlying,
    rank_top_movers,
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

def test_top_mover_ranking_returns_twenty_highest_and_lowest_percent_changes():
    ticks = {}
    for index in range(40):
        symbol = f"STOCK{index:02d}"
        ticks[symbol] = _tick(symbol).model_copy(
            update={
                "symbol": symbol,
                "display_name": symbol,
                "change_percent": float(index - 20),
            }
        )

    gainers, losers = rank_top_movers(ticks, limit=20)

    assert len(gainers) == 20
    assert len(losers) == 20
    assert gainers[0][0] == "STOCK39"
    assert gainers[-1][0] == "STOCK20"
    assert losers[0][0] == "STOCK00"
    assert losers[-1][0] == "STOCK19"
    assert {symbol for symbol, _ in gainers}.isdisjoint(
        {symbol for symbol, _ in losers}
    )


def test_top_mover_ranking_rejects_non_positive_limit():
    import pytest

    with pytest.raises(ValueError, match="positive"):
        rank_top_movers({}, limit=0)
