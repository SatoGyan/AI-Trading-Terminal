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
        assert status.instrument_count == 6
        assert {tick.symbol for tick in snapshot.items} == {
            "NIFTY50",
            "BANKNIFTY",
            "NIFTY-DEMO-CE",
            "NIFTY-DEMO-PE",
            "BANKNIFTY-DEMO-CE",
            "BANKNIFTY-DEMO-PE",
        }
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


@pytest.mark.asyncio
async def test_live_tick_moves_shared_engine_to_live_streaming_state():
    from datetime import UTC, datetime

    from app.market_data.schemas import MarketTick

    engine = MarketDataEngine(mode="OFF")
    engine.prepare_live_feed("SHOONYA")
    engine.publish(
        MarketTick(
            symbol="NFO:123",
            display_name="DEMO-OPTION",
            last_price=105,
            open_price=100,
            high_price=110,
            low_price=95,
            previous_close=98,
            change=7,
            change_percent=7.14,
            volume=2000,
            timestamp=datetime.now(UTC),
            source="SHOONYA",
        )
    )

    assert engine.status().mode == "LIVE"
    assert engine.status().ready is True
    assert engine.status().connection_state == "STREAMING"
    assert engine.snapshot().source == "SHOONYA"
