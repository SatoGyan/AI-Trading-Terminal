from datetime import UTC, date, datetime

from app.strategies.open_equals_low_high import OpenEqualsLowHighStrategy
from app.strategies.schemas import OptionContract, UnderlyingSnapshot


def test_open_equals_low_creates_ce_signal_and_selects_nearest_atm_contract():
    strategy = OpenEqualsLowHighStrategy(stop_points=20, target_points=40)
    snapshot = UnderlyingSnapshot(
        symbol="ABC",
        last_price=101.2,
        open_price=100,
        high_price=102,
        low_price=100,
        volume=1000,
        timestamp=datetime(2026, 12, 31, 4, 0, tzinfo=UTC),
    )
    contracts = [
        OptionContract(symbol="ABC27JAN100CE", underlying="ABC", instrument_token=1,
                       expiry=date(2027, 1, 28), strike=100, option_type="CE", lot_size=25),
        OptionContract(symbol="ABC27JAN105CE", underlying="ABC", instrument_token=2,
                       expiry=date(2027, 1, 28), strike=105, option_type="CE", lot_size=25),
    ]
    signal = strategy.evaluate(snapshot, contracts)
    assert signal is not None
    assert signal.side == "BUY_CE"
    assert signal.option is not None
    assert signal.option.instrument_token == 1
    assert signal.underlying_stop_price == 81.2
    assert signal.underlying_target_price == 141.2
    assert strategy.evaluate(snapshot, contracts) is None


def test_open_equals_high_creates_pe_signal():
    strategy = OpenEqualsLowHighStrategy()
    snapshot = UnderlyingSnapshot(
        symbol="XYZ",
        last_price=98,
        open_price=100,
        high_price=100,
        low_price=97,
        timestamp=datetime(2026, 12, 31, 4, 0, tzinfo=UTC),
    )
    signal = strategy.evaluate(snapshot)
    assert signal is not None
    assert signal.side == "BUY_PE"
    assert signal.reason == "OPEN_EQUALS_HIGH_BEARISH"
    assert signal.underlying_target_price == 58


def test_strategy_ignores_flat_ambiguous_and_inconsistent_bars():
    strategy = OpenEqualsLowHighStrategy()
    flat = UnderlyingSnapshot(
        symbol="NIFTY", last_price=100, open_price=100, high_price=100, low_price=100,
        timestamp=datetime(2026, 12, 31, 4, 0, tzinfo=UTC),
    )
    inconsistent = UnderlyingSnapshot(
        symbol="BANKNIFTY", last_price=99, open_price=100, high_price=101, low_price=100,
        timestamp=datetime(2026, 12, 31, 4, 0, tzinfo=UTC),
    )
    assert strategy.evaluate(flat) is None
    assert strategy.evaluate(inconsistent) is None
