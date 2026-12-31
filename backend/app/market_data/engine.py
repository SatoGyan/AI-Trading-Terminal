import asyncio
import random
from collections.abc import Callable
from datetime import UTC, datetime

from app.core.config import get_settings
from app.market_data.schemas import MarketDataStatus, MarketSnapshotResponse, MarketTick


class MarketDataEngine:
    """Common in-memory market data hub used by demo and broker feed adapters."""

    _DEMO_INSTRUMENTS = (
        {
            "symbol": "NIFTY50",
            "display_name": "NIFTY 50 · DEMO",
            "base": 10000.0,
            "previous_close": 9980.0,
        },
        {
            "symbol": "BANKNIFTY",
            "display_name": "BANKNIFTY · DEMO",
            "base": 20000.0,
            "previous_close": 19920.0,
        },
        {
            "symbol": "NIFTY-DEMO-CE",
            "display_name": "NIFTY 50 CALL · DEMO",
            "base": 100.0,
            "previous_close": 98.0,
        },
        {
            "symbol": "NIFTY-DEMO-PE",
            "display_name": "NIFTY 50 PUT · DEMO",
            "base": 110.0,
            "previous_close": 109.0,
        },
        {
            "symbol": "BANKNIFTY-DEMO-CE",
            "display_name": "BANKNIFTY CALL · DEMO",
            "base": 150.0,
            "previous_close": 148.0,
        },
        {
            "symbol": "BANKNIFTY-DEMO-PE",
            "display_name": "BANKNIFTY PUT · DEMO",
            "base": 160.0,
            "previous_close": 159.0,
        },
    )

    def __init__(
        self,
        mode: str = "OFF",
        tick_interval_seconds: float = 1.0,
        random_seed: int = 42,
    ) -> None:
        normalized_mode = mode.strip().upper()
        if normalized_mode not in {"OFF", "SIMULATED"}:
            raise ValueError("Market data mode must be OFF or SIMULATED")
        if tick_interval_seconds <= 0:
            raise ValueError("tick_interval_seconds must be positive")
        self.mode = normalized_mode
        self.tick_interval_seconds = tick_interval_seconds
        self._random = random.Random(random_seed)
        self._latest: dict[str, MarketTick] = {}
        self._task: asyncio.Task[None] | None = None
        self._last_tick_at: datetime | None = None
        self._provider = (
            "Local deterministic simulator"
            if normalized_mode == "SIMULATED"
            else "Disabled"
        )
        self._connection_state = "DISCONNECTED"
        self._tick_handler: Callable[[MarketTick], None] | None = None
        self._volume = {item["symbol"]: 0 for item in self._DEMO_INSTRUMENTS}

    async def start(self) -> None:
        if self.mode != "SIMULATED" or (self._task and not self._task.done()):
            return
        self._task = asyncio.create_task(self._run(), name="market-data-simulator")

    async def stop(self) -> None:
        if self._task is None:
            return
        self._task.cancel()
        try:
            await self._task
        except asyncio.CancelledError:
            pass
        self._task = None

    async def _run(self) -> None:
        while True:
            now = datetime.now(UTC)
            for instrument in self._DEMO_INSTRUMENTS:
                symbol = instrument["symbol"]
                previous = self._latest.get(symbol)
                previous_price = previous.last_price if previous else instrument["base"]
                drift = self._random.uniform(-0.0007, 0.0007)
                last_price = max(1.0, previous_price * (1.0 + drift))
                open_price = instrument["base"]
                high_price = max(
                    previous.high_price if previous else open_price, last_price
                )
                low_price = min(
                    previous.low_price if previous else open_price, last_price
                )
                self._volume[symbol] += self._random.randint(1, 250)
                change = last_price - instrument["previous_close"]
                tick = MarketTick(
                    symbol=symbol,
                    display_name=instrument["display_name"],
                    last_price=round(last_price, 2),
                    open_price=round(open_price, 2),
                    high_price=round(high_price, 2),
                    low_price=round(low_price, 2),
                    previous_close=instrument["previous_close"],
                    change=round(change, 2),
                    change_percent=round(
                        (change / instrument["previous_close"]) * 100, 2
                    ),
                    volume=self._volume[symbol],
                    timestamp=now,
                    source="SIMULATED",
                )
                self.publish(tick)
                if self._tick_handler is not None:
                    self._tick_handler(tick)
            await asyncio.sleep(self.tick_interval_seconds)

    def set_tick_handler(
        self,
        handler: Callable[[MarketTick], None] | None,
    ) -> None:
        self._tick_handler = handler

    def publish(self, tick: MarketTick) -> None:
        self._latest[tick.symbol] = tick
        self._last_tick_at = tick.timestamp
        if tick.source == "SIMULATED":
            self.mode = "SIMULATED"
            self._provider = "Local deterministic simulator"
        else:
            self.mode = "LIVE"
            self._provider = tick.source
        self._connection_state = "STREAMING"

    def prepare_live_feed(self, provider: str) -> None:
        normalized = provider.strip().upper()
        if normalized not in {"SHOONYA", "ZERODHA"}:
            raise ValueError("Unsupported live market data provider")
        self._latest.clear()
        self._last_tick_at = None
        self._provider = normalized
        self.mode = "LIVE"
        self._connection_state = "CONNECTING"

    def set_connection_state(self, state: str) -> None:
        allowed_states = {
            "DISCONNECTED",
            "CONNECTING",
            "CONNECTED",
            "STREAMING",
            "STALE",
            "ERROR",
        }
        if state not in allowed_states:
            raise ValueError("Invalid market data connection state")
        self._connection_state = state

    def disable(self) -> None:
        self._latest.clear()
        self._last_tick_at = None
        self.mode = "OFF"
        self._provider = "Disabled"
        self._connection_state = "DISCONNECTED"

    def status(self) -> MarketDataStatus:
        now = datetime.now(UTC)
        state = self._connection_state
        if (
            self.mode == "LIVE"
            and self._last_tick_at is not None
            and (now - self._last_tick_at).total_seconds() > 15
        ):
            state = "STALE"
        return MarketDataStatus(
            mode=self.mode,
            ready=bool(self._latest) and state == "STREAMING",
            simulated=self.mode == "SIMULATED",
            provider=self._provider,
            instrument_count=len(self._latest),
            last_tick_at=self._last_tick_at,
            connection_state=state,
        )

    def snapshot(self) -> MarketSnapshotResponse:
        items = list(self._latest.values())
        source = items[0].source if items else (
            "SIMULATED" if self.mode == "SIMULATED" else "NONE"
        )
        return MarketSnapshotResponse(
            source=source,
            simulated=bool(items) and all(item.source == "SIMULATED" for item in items),
            items=items,
        )


market_data_engine = MarketDataEngine(mode=get_settings().market_data_mode)
