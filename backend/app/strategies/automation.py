import asyncio
import logging
from datetime import UTC, date, datetime, time
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.config import get_settings
from app.db.models.instrument import Instrument
from app.db.models.strategy_automation import StrategyAutomationState
from app.db.models.strategy_signal import StrategySignalRecord
from app.instruments.service import INDEX_SYMBOL_ALIASES, INDEX_UNDERLYINGS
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


def rank_top_movers(
    ticks_by_underlying: dict[str, MarketTick], limit: int = 20
) -> tuple[list[tuple[str, MarketTick]], list[tuple[str, MarketTick]]]:
    if limit < 1:
        raise ValueError("Top mover limit must be positive")
    ranked = sorted(
        ticks_by_underlying.items(),
        key=lambda item: (item[1].change_percent, item[0]),
    )
    losers = ranked[:limit]
    gainers = list(reversed(ranked[-limit:]))
    return gainers, losers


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
        "last_scan_reason": state.last_scan_reason,
        "fno_universe_size": state.fno_universe_size,
        "fresh_fno_ticks": state.fresh_fno_ticks,
        "top_gainers": state.top_gainers or [],
        "top_losers": state.top_losers or [],
        "signals_created": state.signals_created,
        "paper_trades_opened": state.paper_trades_opened,
        "scan_interval_seconds": get_settings().strategy_scan_interval_seconds,
        "top_movers_limit": 20,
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
            state.last_scan_reason = "OUTSIDE_NSE_MARKET_HOURS"
            state.last_error = None
            await db.commit()
            return

        feed = market_feed_manager.status()
        source = str(feed.get("broker") or "").upper()
        if (
            source != "ZERODHA"
            or feed.get("mode") != "LIVE"
            or feed.get("connection_state") != "STREAMING"
            or not feed.get("ready")
        ):
            state.status = "WAITING_FOR_ZERODHA_LIVE_FEED"
            state.last_scan_reason = "WAITING_FOR_FRESH_ZERODHA_FEED"
            state.last_error = None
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

        underlying_result = await db.execute(
            select(Instrument.underlying)
            .where(
                Instrument.source == "ZERODHA",
                Instrument.exchange == "NFO",
                Instrument.instrument_type.in_(("CE", "PE")),
                Instrument.expiry >= day,
            )
            .distinct()
        )
        fno_underlyings = {
            str(value).strip().upper()
            for (value,) in underlying_result.all()
            if value and str(value).strip()
        }
        state.fno_universe_size = len(fno_underlyings)
        if not fno_underlyings:
            state.status = "WAITING_FOR_INSTRUMENT_MASTER"
            state.last_scan_reason = "SYNC_ZERODHA_NFO_MASTER"
            state.last_error = "No current NFO option underlyings found in the synced master"
            state.fresh_fno_ticks = 0
            state.top_gainers = []
            state.top_losers = []
            await db.commit()
            return

        equity_underlyings = fno_underlyings - INDEX_UNDERLYINGS
        equity_result = await db.execute(
            select(Instrument).where(
                Instrument.source == "ZERODHA",
                Instrument.exchange == "NSE",
                Instrument.instrument_type == "EQ",
                Instrument.trading_symbol.in_(equity_underlyings or {"__NO_MATCH__"}),
            )
        )
        equity_rows = list(equity_result.scalars().all())
        index_result = await db.execute(
            select(Instrument).where(
                Instrument.source == "ZERODHA",
                Instrument.exchange == "NSE",
                Instrument.segment == "INDICES",
            )
        )
        index_rows = list(index_result.scalars().all())

        spot_by_underlying: dict[str, Instrument] = {}
        symbol_to_underlying: dict[str, str] = {}
        equity_symbol_aliases = {
            "".join(ch for ch in underlying if ch.isalnum()): underlying
            for underlying in equity_underlyings
        }
        for row in equity_rows:
            symbol_key = "".join(ch for ch in row.trading_symbol.upper() if ch.isalnum())
            underlying = equity_symbol_aliases.get(symbol_key)
            if underlying is not None:
                spot_by_underlying[underlying] = row
                symbol_to_underlying[symbol_key] = underlying

        index_alias_lookup = {
            "".join(ch for ch in alias.upper() if ch.isalnum()): underlying
            for underlying, aliases in INDEX_SYMBOL_ALIASES.items()
            for alias in aliases
        }
        for row in index_rows:
            symbol_key = "".join(ch for ch in row.trading_symbol.upper() if ch.isalnum())
            underlying = index_alias_lookup.get(symbol_key)
            if underlying and underlying in fno_underlyings:
                spot_by_underlying[underlying] = row
                symbol_to_underlying[symbol_key] = underlying

        missing_spot_underlyings = sorted(fno_underlyings - set(spot_by_underlying))
        if missing_spot_underlyings:
            state.status = "WAITING_FOR_SPOT_INSTRUMENT_MAPPING"
            state.last_scan_reason = "MISSING_NSE_SPOT_OR_INDEX_INSTRUMENTS"
            state.last_error = (
                f"{len(missing_spot_underlyings)} F&O underlyings are missing an NSE spot/index "
                f"mapping: {', '.join(missing_spot_underlyings[:10])}"
            )
            state.fresh_fno_ticks = 0
            state.top_gainers = []
            state.top_losers = []
            await db.commit()
            return


        active_mappings = {
            int(item["token"]): str(item["symbol"])
            for item in feed.get("subscription_mappings", [])
        }
        subscribed_tokens = set(active_mappings)
        missing_tokens = [
            row.token for row in spot_by_underlying.values()
            if row.token not in subscribed_tokens
        ]
        if missing_tokens:
            state.status = "WAITING_FOR_FNO_FEED_SUBSCRIPTIONS"
            state.last_scan_reason = (
                f"RECONNECT_FEED_WITH_FNO_UNIVERSE_TOKENS_{len(missing_tokens)}_MISSING"
            )
            state.last_error = (
                f"{len(missing_tokens)} of {len(spot_by_underlying)} F&O spot/index "
                "tokens are not subscribed. Disconnect and reconnect Zerodha Live Feed."
            )
            state.fresh_fno_ticks = 0
            await db.commit()
            return

        snapshot = market_data_engine.snapshot()
        fresh_ticks = [
            tick for tick in snapshot.items
            if tick.source == "ZERODHA" and _tick_is_fresh(tick, now)
        ]
        ticks_by_underlying: dict[str, MarketTick] = {}
        for tick in fresh_ticks:
            key = "".join(ch for ch in tick.symbol.upper() if ch.isalnum())
            underlying = symbol_to_underlying.get(key)
            if underlying is not None:
                ticks_by_underlying[underlying] = tick

        state.fresh_fno_ticks = len(ticks_by_underlying)
        if not ticks_by_underlying:
            state.status = "WAITING_FOR_FNO_UNDERLYING_TICKS"
            state.last_scan_reason = "NO_FRESH_FNO_EQUITY_OR_INDEX_TICKS"
            state.last_error = None
            await db.commit()
            return

        gainers, losers = rank_top_movers(ticks_by_underlying, limit=20)
        state.top_gainers = [
            {
                "symbol": symbol,
                "change_percent": round(tick.change_percent, 2),
                "last_price": round(tick.last_price, 2),
            }
            for symbol, tick in gainers
        ]
        state.top_losers = [
            {
                "symbol": symbol,
                "change_percent": round(tick.change_percent, 2),
                "last_price": round(tick.last_price, 2),
            }
            for symbol, tick in losers
        ]

        # Strategy rules are applied only to the top 20 F&O gainers and top 20
        # F&O losers. A ticker can appear in both lists in a very small universe.
        selected = dict(gainers)
        selected.update(losers)
        state.status = "SCANNING_TOP_FNO_MOVERS"
        state.last_scan_reason = "EVALUATING_OPEN_LOW_HIGH_ON_TOP_20_MOVERS"
        state.last_error = None
        await db.commit()

        outcomes: list[str] = []
        for underlying, tick in selected.items():
            spot_instrument = spot_by_underlying.get(underlying)
            tick_size = (
                float(spot_instrument.tick_size)
                if spot_instrument is not None and spot_instrument.tick_size > 0
                else 0.05
            )
            try:
                outcome = await self._scan_underlying(
                    db, state, source, underlying, tick, now, tick_size
                )
                outcomes.append(outcome)
            except Exception as exc:
                await db.rollback()
                logger.exception("F&O underlying scan failed: %s", underlying)
                state = await get_or_create_state(db)
                state.last_error = f"{underlying}: {type(exc).__name__}"[:255]
                outcomes.append("SCAN_ERROR")
                await db.commit()

        # Keep the full live snapshot here: pending records match option symbols,
        # not the NSE cash/index ticks used for the top-mover ranking.
        await self._process_waiting_signals(db, source, fresh_ticks, now)
        state = await get_or_create_state(db)
        if "SIGNAL_CREATED" in outcomes:
            state.last_scan_reason = "SIGNAL_CREATED_WAITING_FOR_OPTION_PREMIUM"
        elif "OPEN_LOW_HIGH_NOT_MET" in outcomes:
            state.last_scan_reason = "NO_OPEN_LOW_HIGH_SETUP_IN_TOP_20_MOVERS"
        elif "NO_OPTION_CONTRACTS" in outcomes:
            state.last_scan_reason = "NO_MATCHING_OPTION_CONTRACTS_IN_NFO_MASTER"
        elif outcomes and all(item == "ALREADY_SIGNALLED_TODAY" for item in outcomes):
            state.last_scan_reason = "DAILY_SIGNAL_LIMIT_ALREADY_REACHED_FOR_TOP_MOVERS"
        else:
            state.last_scan_reason = "TOP_20_FNO_GAINERS_LOSERS_SCANNED"
        state.status = "ACTIVE_PAPER_SCANNER"
        state.last_scan_at = now
        await db.commit()

    async def _scan_underlying(
        self,
        db,
        state,
        source: str,
        underlying: str,
        tick: MarketTick,
        now: datetime,
        tick_size: float,
    ) -> str:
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
            return "ALREADY_SIGNALLED_TODAY"

        rows_result = await db.execute(
            select(Instrument).where(
                Instrument.source == "ZERODHA",
                Instrument.exchange == "NFO",
                Instrument.underlying == underlying,
                Instrument.instrument_type.in_(("CE", "PE")),
                Instrument.expiry >= day,
            ).order_by(Instrument.expiry.asc(), Instrument.strike.asc()).limit(3000)
        )
        instruments = list(rows_result.scalars().all())
        if not instruments:
            return "NO_OPTION_CONTRACTS"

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
            if item.expiry is not None
            and item.strike is not None
            and item.strike > 0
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
            tick_size=tick_size,
            timestamp=_aware_utc(tick.timestamp),
        )
        signal = strategy.evaluate(strategy_snapshot, contracts)
        if signal is None or signal.option is None:
            return "OPEN_LOW_HIGH_NOT_MET"

        option = signal.option
        feed_symbol = option.symbol
        signal_key = f"AUTO:{STRATEGY_ID}:ZERODHA:{underlying}:{day:%Y%m%d}"
        record = StrategySignalRecord(
            signal_key=signal_key,
            strategy_id=STRATEGY_ID,
            source="ZERODHA",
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
            return "ALREADY_SIGNALLED_TODAY"

        state = await get_or_create_state(db)
        state.signals_created += 1
        state.last_signal_at = now
        await db.commit()

        subscribed = await market_feed_manager.subscribe_instrument(
            "ZERODHA", option.exchange, option.instrument_token, option.symbol
        )
        if not subscribed:
            state = await get_or_create_state(db)
            state.last_error = "Could not subscribe the selected Zerodha option feed"
            await db.commit()
        return "SIGNAL_CREATED"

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
