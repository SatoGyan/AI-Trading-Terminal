import asyncio

import pytest

from app.market_data.engine import MarketDataEngine


@pytest.mark.asyncio
async def test_simulated_market_feed_publishes_explicit_demo_ticks():
    engine = MarketDataEngine(mode="SIMULATED", tick_interval_seconds=0.01, random_seed=7)
    await engine.start()
    try:
        await asyncio.sleep(0.03)
        status = engine.status()
        snapshot = engine.snapshot()

        assert status.ready is True
        assert status.simulated is True
        assert status.instrument_count == 2
        assert {tick.symbol for tick in snapshot.items} == {"NIFTY50", "BANKNIFTY"}
        assert all(tick.source == "SIMULATED" for tick in snapshot.items)
        assert all("DEMO" in tick.display_name for tick in snapshot.items)
    finally:
        await engine.stop()


@pytest.mark.asyncio
async def test_market_feed_off_is_not_ready_and_does_not_create_ticks():
    engine = MarketDataEngine(mode="OFF")
    await engine.start()

    assert engine.status().ready is False
    assert engine.status().simulated is False
    assert engine.snapshot().items == []


def test_market_data_engine_rejects_unknown_mode():
    with pytest.raises(ValueError, match="Market data mode"):
        MarketDataEngine(mode="LIVE")
