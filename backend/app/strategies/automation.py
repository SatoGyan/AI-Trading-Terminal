import asyncio
import logging
from datetime import UTC, date, datetime, time
from decimal import Decimal, ROUND_HALF_UP
from zoneinfo import ZoneInfo

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.config import get_settings
from app.db.models.instrument import Instrument
from app.db.models.strategy_automation import StrategyAutomationState
from app.db.models.strategy_signal import StrategySignalRecord
from app.db.session import get_engine
from app.market_data.engine import market_data_engine
from app.market_data.manager import market_feed_manager
from app.market_data.schemas import MarketTick
from app.strategies.open_equals_low_high import OpenEqualsLowHighStrategy
from app.strategies.schemas import OptionContract, UnderlyingSnapshot
from app.trading.schemas import PaperTradeOpenRequest
from app.trading.service import open_paper_trade

logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")
STRATEGY_ID = "OPEN_EQUALS_LOW_HIGH"
FRESH_TICK_SECONDS = 15
MARKET_OPEN = time(9, 15)
MARKET_CLOSE = time(15, 30)


def india_session_date(now: datetime | None = None) -> date:
    moment = now or datetime.now(UTC)
    if moment.tzinfo is None or moment.utcoffset() is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(IST).date()


def is_market_session_open(now: datetime | None = None) -> bool:
    moment = now or datetime.now(UTC)
    if moment.tzinfo is None or moment.utcoffset() is None:
        moment = moment.replace(tzinfo=UTC)
    local = moment.astimezone(IST)
    return local.weekday() < 5 and MARKET_OPEN <= local.time().replace(tzinfo=None) < MARKET_CLOSE


def normalize_underlying(tick: MarketTick) -> str | None:
    # Match exact index aliases only. An option symbol such as BANKNIFTY...CE
    # must never be mistaken for the underlying index quote.
    aliases = {
        "".join(ch for ch in value.upper() if ch.isalnum())
        for value in (tick.symbol, tick.display_name)
    }
    if aliases.intersection({"BANKNIFTY", "NIFTYBANK", "NIFTYBANKINDEX"}):
        return "BANKNIFTY"
    if aliases.intersection({"NIFTY50", "NIFTY", "NIFTY50INDEX"}):
        return "NIFTY"
    return None


def _aware_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _tick_is_fresh(tick: MarketTick, now: datetime) -> bool:
    age = (now - _aware_utc(tick.timestamp)).total_seconds()
    return -2 <= age <= FRESH_TICK_SECONDS and tick.last_price > 0


def _round_to_tick(price: Decimal, tick_size: Decimal) -> Decimal:
    if tick_size <= 0:
        raise ValueError("Option tick size must be positive")
    increments = (price / tick_size).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return increments * tick_size


async def get_or_create_state(db) -> StrategyAutomationState:
    await db.execute(
        pg_insert(StrategyAutomationState)
        .values(id=1, enabled=False, status="DISABLED")
        .on_conflict_do_nothing(index_elements=["id"])
    )
    await db.commit()
    result = await db.execute(
        select(StrategyAutomationState).where(StrategyAutomationState.id == 1)
    )
    return result.scalar_one()


async def set_automation_enabled(db, enabled: bool) -> StrategyAutomationState:
    state = await get_or_create_state(db)
    state.enabled = enabled
    state.status = "ARMED" if enabled else "DISABLED"
    state.last_error = None
    await db.commit()
    await db.refresh(state)
    return state


async def automation_status(db) -> dict[str, object]:
    state = await get_or_create_state(db)
    feed = market_feed_manager.status()
    return {
        "enabled": state.enabled,
        "status": state.status,
        "strategy_id": STRATEGY_ID,
        "mode": "PAPER",
        "source": feed.get("broker"),
        "feed_state": feed.get("connection_state"),
        "feed_ready": bool(feed.get("ready")) and feed.get("mode") == "LIVE",
        "last_scan_at": state.last_scan_at.isoformat() if state.last_scan_at else None,
        "last_signal_at": state.last_signal_at.isoformat() if state.last_signal_at else None,
        "last_error": state.last_error,
        "signals_created": state.signals_created,
        "paper_trades_opened": state.paper_trades_opened,
        "scan_interval_seconds": get_settings().strategy_scan_interval_seconds,
        "option_stop_loss_pct": get_settings().paper_option_stop_loss_pct,
        "option_target_pct": get_settings().paper_option_target_pct,
    }


class StrategyAutomationManager:
    """Single-process IST scheduler; the database signal key is the durable daily guard."""

    def __init__(self) -> None:
        self._task: asyncio.Task[None] | None = None
        self._session_factory: async_sessionmaker | None = None

    async def start(self) -> None:
        if self._task is not None and not self._task.done():
            return
        self._session_factory = async_sessionmaker(
            get_engine(), expire_on_commit=False
        )
        self._task = asyncio.create_task(self._run(), name="strategy-automation")

    async def shutdown(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None
        self._session_factory = None

    async def _run(self) -> None:
        interval = get_settings().strategy_scan_interval_seconds
        while True:
            try:
                if self._session_factory is not None:
                    async with self._session_factory() as db:
                        state = await get_or_create_state(db)
                        if state.enabled:
                            await self._scan_once(db, state)
                        elif state.status != "DISABLED":
                            state.status = "DISABLED"
                            await db.commit()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Strategy automation scan cycle failed")
            await asyncio.sleep(interval)

    async def _scan_once(self, db, state: StrategyAutomationState) -> None:
        now = datetime.now(UTC)
        state.last_scan_at = now
        if not is_market_session_open(now):
            state.status = "OUTSIDE_MARKET_HOURS"
            state.last_error = None
            await db.commit()
            return

        feed = market_feed_manager.status()
        source = str(feed.get("broker") or "").upper()
        if (
            feed.get("mode") != "LIVE"
            or feed.get("connection_state") != "STREAMING"
            or not feed.get("ready")
            or source not in {"ZERODHA", "SHOONYA"}
        ):
            state.status = "WAITING_FOR_FRESH_LIVE_FEED"
            state.last_error = None
            await db.commit()
            return

        snapshot = market_data_engine.snapshot()
        ticks = [
            tick for tick in snapshot.items
            if tick.source == source and _tick_is_fresh(tick, now)
        ]
        if not ticks:
            state.status = "WAITING_FOR_FRESH_LIVE_TICKS"
            await db.commit()
            return

        day = india_session_date(now)
        await db.execute(
            update(StrategySignalRecord)
            .where(
                StrategySignalRecord.status == "WAITING_OPTION_TICK",
                StrategySignalRecord.session_date < day,
            )
            .values(
                status="REJECTED",
                risk_reason="SESSION_ENDED_WITHOUT_OPTION_TICK",
            )
        )
        state.status = "SCANNING"
        state.last_error = None
        await db.commit()

        index_ticks = 0
        for tick in ticks:
            underlying = normalize_underlying(tick)
            if underlying is not None:
                index_ticks += 1
                try:
                    await self._scan_underlying(db, state, source, underlying, tick, now)
                except Exception as exc:
                    await db.rollback()
                    logger.exception("Underlying scan failed: %s", underlying)
                    state = await get_or_create_state(db)
                    state.last_error = f"{underlying}: {type(exc).__name__}"[:255]
                    await db.commit()

        await self._process_waiting_signals(db, source, ticks, now)
        state = await get_or_create_state(db)
        if state.enabled and state.status == "SCANNING":
            state.status = (
                "ACTIVE_PAPER_SCANNER" if index_ticks else "WAITING_FOR_INDEX_TICKS"
            )
        state.last_scan_at = now
        await db.commit()

    async def _scan_underlying(
        self, db, state, source: str, underlying: str, tick: MarketTick, now: datetime
    ) -> None:
        day = india_session_date(now)
        existing = await db.execute(
            select(StrategySignalRecord.id).where(
                StrategySignalRecord.strategy_id == STRATEGY_ID,
                StrategySignalRecord.source == source,
                StrategySignalRecord.underlying == underlying,
                StrategySignalRecord.session_date == day,
            ).limit(1)
        )
        if existing.scalar_one_or_none() is not None:
            return

        rows_result = await db.execute(
            select(Instrument).where(
                Instrument.source == source,
                Instrument.exchange == "NFO",
                Instrument.underlying == underlying,
                Instrument.instrument_type.in_(("CE", "PE")),
                Instrument.expiry >= day,
            ).order_by(Instrument.expiry.asc(), Instrument.strike.asc()).limit(3000)
        )
        instruments = list(rows_result.scalars().all())
        if not instruments:
            state.status = "WAITING_FOR_INSTRUMENT_MASTER"
            state.last_error = f"No synced NFO option contracts for {underlying}"
            await db.commit()
            return

        contracts = [
            OptionContract(
                symbol=item.trading_symbol,
                underlying=item.underlying,
                instrument_token=item.token,
                exchange=item.exchange,
                expiry=item.expiry,
                strike=float(item.strike or 0),
                option_type=item.instrument_type,
                lot_size=item.lot_size,
                tick_size=float(item.tick_size),
            )
            for item in instruments
            if item.expiry is not None and item.strike is not None and item.strike > 0
            and item.instrument_type in {"CE", "PE"}
        ]
        strategy = OpenEqualsLowHighStrategy(stop_points=20, target_points=40)
        strategy_snapshot = UnderlyingSnapshot(
            symbol=underlying,
            last_price=tick.last_price,
            open_price=tick.open_price,
            high_price=tick.high_price,
            low_price=tick.low_price,
            volume=tick.volume,
            tick_size=0.05,
            timestamp=_aware_utc(tick.timestamp),
        )
        signal = strategy.evaluate(strategy_snapshot, contracts)
        if signal is None or signal.option is None:
            return

        option = signal.option
        feed_symbol = (
            option.symbol if source == "ZERODHA"
            else f"{option.exchange}:{option.instrument_token}"
        )
        signal_key = f"AUTO:{STRATEGY_ID}:{source}:{underlying}:{day:%Y%m%d}"
        record = StrategySignalRecord(
            signal_key=signal_key,
            strategy_id=STRATEGY_ID,
            source=source,
            underlying=underlying,
            session_date=day,
            side=signal.side,
            reason=signal.reason,
            underlying_price=Decimal(str(signal.underlying_price)),
            underlying_stop_price=Decimal(str(signal.underlying_stop_price)),
            underlying_target_price=Decimal(str(signal.underlying_target_price)),
            option_symbol=option.symbol,
            option_feed_symbol=feed_symbol,
            option_instrument_token=option.instrument_token,
            option_exchange=option.exchange,
            option_expiry=option.expiry,
            option_strike=Decimal(str(option.strike)),
            option_lot_size=option.lot_size,
            option_tick_size=Decimal(str(option.tick_size)),
            status="WAITING_OPTION_TICK",
        )
        db.add(record)
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
            return

        state = await get_or_create_state(db)
        state.signals_created += 1
        state.last_signal_at = now
        await db.commit()

        subscribed = await market_feed_manager.subscribe_instrument(
            source, option.exchange, option.instrument_token, option.symbol
        )
        if not subscribed:
            state = await get_or_create_state(db)
            state.last_error = f"Could not subscribe selected {source} option feed"
            await db.commit()

    async def _process_waiting_signals(
        self, db, source: str, ticks: list[MarketTick], now: datetime
    ) -> None:
        if self._session_factory is None:
            return
        tick_map = {
            (tick.source, tick.symbol): tick for tick in ticks
        }
        day = india_session_date(now)
        result = await db.execute(
            select(StrategySignalRecord).where(
                StrategySignalRecord.source == source,
                StrategySignalRecord.session_date == day,
                StrategySignalRecord.status == "WAITING_OPTION_TICK",
            ).order_by(StrategySignalRecord.created_at.asc())
        )
        pending = list(result.scalars().all())
        settings = get_settings()
        stop_factor = Decimal(str(settings.paper_option_stop_loss_pct)) / Decimal("100")
        target_factor = Decimal(str(settings.paper_option_target_pct)) / Decimal("100")

        for signal in pending:
            await market_feed_manager.subscribe_instrument(
                signal.source,
                signal.option_exchange,
                signal.option_instrument_token,
                signal.option_symbol,
            )
            option_tick = tick_map.get((signal.source, signal.option_feed_symbol))
            if option_tick is None or not _tick_is_fresh(option_tick, now):
                continue

            entry = Decimal(str(option_tick.last_price))
            tick_size = Decimal(str(signal.option_tick_size))
            stop = _round_to_tick(entry * (Decimal("1") - stop_factor), tick_size)
            target = _round_to_tick(entry * (Decimal("1") + target_factor), tick_size)
            if stop <= 0 or not stop < entry < target:
                signal.status = "REJECTED"
                signal.risk_reason = "INVALID_OPTION_PREMIUM_EXIT_LEVELS"
                await db.commit()
                continue

            payload = PaperTradeOpenRequest(
                source=signal.source,
                symbol=signal.option_feed_symbol,
                underlying=signal.underlying,
                instrument_token=signal.option_instrument_token,
                strategy_id=signal.strategy_id,
                side=signal.side,
                entry_price=entry,
                stop_loss=stop,
                target_price=target,
                lot_size=signal.option_lot_size,
                ai_confidence=0.5,
                signal_key=signal.signal_key,
            )
            async with self._session_factory() as trade_db:
                accepted, decision, trade = await open_paper_trade(trade_db, payload)

            signal.option_entry_price = entry
            signal.option_stop_loss = stop
            signal.option_target_price = target
            signal.risk_reason = decision.reason
            if accepted and trade is not None:
                signal.status = "PAPER_OPENED"
                signal.paper_trade_id = trade.id
                state = await get_or_create_state(db)
                state.paper_trades_opened += 1
                await db.commit()
            else:
                signal.status = "REJECTED"
                await db.commit()


strategy_automation_manager = StrategyAutomationManager()
