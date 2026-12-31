from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.db.models.paper_trade import PaperTrade
from app.market_data.schemas import MarketTick
from app.trading.schemas import PaperTradeOpenRequest
from app.trading.service import (
    close_paper_trade,
    list_paper_trades,
    open_paper_trade,
    paper_account_summary,
    process_paper_tick,
)


@pytest_asyncio.fixture
async def db_session():
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        yield session
        await session.rollback()
    await engine.dispose()


def _payload(signal_key: str, symbol: str) -> PaperTradeOpenRequest:
    return PaperTradeOpenRequest(
        source="SIMULATED",
        symbol=symbol,
        underlying="NIFTY",
        strategy_id="TEST_STRATEGY",
        side="BUY_CE",
        entry_price=Decimal("100"),
        stop_loss=Decimal("95"),
        target_price=Decimal("120"),
        lot_size=25,
        ai_confidence=0.5,
        signal_key=signal_key,
    )


@pytest.mark.asyncio
async def test_paper_trade_persists_sizes_in_lots_and_auto_exits_at_target(db_session):
    key = f"test-{uuid4()}"
    symbol = f"TEST:{uuid4().hex[:12]}"
    accepted, decision, trade = await open_paper_trade(
        db_session, _payload(key, symbol)
    )
    assert accepted is True
    assert decision.approved is True
    assert trade is not None
    assert trade.mode == "PAPER"
    assert trade.quantity == trade.lot_size * trade.lots
    assert trade.status == "OPEN"

    tick = MarketTick(
        symbol=symbol,
        display_name=symbol,
        last_price=Decimal("120"),
        open_price=Decimal("100"),
        high_price=Decimal("120"),
        low_price=Decimal("99"),
        previous_close=Decimal("98"),
        change=Decimal("22"),
        change_percent=Decimal("22.45"),
        volume=1000,
        timestamp=datetime.now(UTC),
        source="SIMULATED",
    )
    processed = await process_paper_tick(db_session, tick)
    assert processed == 1

    history = await list_paper_trades(db_session, status="CLOSED")
    closed = next(item for item in history if item.id == trade.id)
    assert closed.exit_reason == "TARGET"
    assert closed.exit_price == Decimal("120")
    assert closed.realized_pnl == Decimal(str(20 * closed.quantity)).quantize(
        Decimal("0.01")
    )
    assert closed.unrealized_pnl == Decimal("0")

    summary = await paper_account_summary(db_session)
    assert summary["realized_pnl"] >= Decimal("0")
    await db_session.execute(delete(PaperTrade).where(PaperTrade.signal_key == key))
    await db_session.commit()


@pytest.mark.asyncio
async def test_paper_trade_can_be_closed_manually(db_session):
    key = f"test-{uuid4()}"
    symbol = f"TEST:{uuid4().hex[:12]}"
    accepted, _, trade = await open_paper_trade(db_session, _payload(key, symbol))
    assert accepted and trade is not None

    closed = await close_paper_trade(
        db_session, trade.id, Decimal("98.50"), reason="MANUAL"
    )
    assert closed is not None
    assert closed.status == "CLOSED"
    assert closed.exit_reason == "MANUAL"
    assert closed.realized_pnl == Decimal("-1.50") * closed.quantity

    await db_session.execute(delete(PaperTrade).where(PaperTrade.signal_key == key))
    await db_session.commit()


@pytest.mark.asyncio
async def test_paper_trade_risk_rejects_when_daily_trade_limit_reached(db_session):
    settings = get_settings()
    original = settings.paper_max_trades_per_day
    settings.paper_max_trades_per_day = 1
    key = f"test-{uuid4()}"
    symbol = f"TEST:{uuid4().hex[:12]}"
    try:
        accepted, _, trade = await open_paper_trade(db_session, _payload(key, symbol))
        assert accepted and trade is not None
        await db_session.commit()

        rejected, decision, no_trade = await open_paper_trade(
            db_session, _payload(f"test-{uuid4()}", f"TEST:{uuid4().hex[:12]}")
        )
        assert rejected is False
        assert decision.reason == "MAX_TRADES_PER_DAY_REACHED"
        assert no_trade is None
    finally:
        settings.paper_max_trades_per_day = original
        await db_session.execute(delete(PaperTrade).where(PaperTrade.signal_key == key))
        await db_session.commit()


@pytest.mark.asyncio
async def test_paper_trade_ignores_same_symbol_tick_from_other_provider(db_session):
    key = f"test-{uuid4()}"
    symbol = f"TEST:{uuid4().hex[:12]}"
    accepted, _, trade = await open_paper_trade(db_session, _payload(key, symbol))
    assert accepted and trade is not None

    wrong_source_tick = MarketTick(
        symbol=symbol,
        display_name=symbol,
        last_price=Decimal("130"),
        open_price=Decimal("100"),
        high_price=Decimal("130"),
        low_price=Decimal("100"),
        previous_close=Decimal("99"),
        change=Decimal("31"),
        change_percent=Decimal("31.31"),
        volume=1000,
        timestamp=datetime.now(UTC),
        source="SHOONYA",
    )
    processed = await process_paper_tick(db_session, wrong_source_tick)
    assert processed == 0

    open_trades = await list_paper_trades(db_session, status="OPEN")
    persisted = next(item for item in open_trades if item.id == trade.id)
    assert persisted.current_price == Decimal("100")
    await db_session.execute(delete(PaperTrade).where(PaperTrade.signal_key == key))
    await db_session.commit()
