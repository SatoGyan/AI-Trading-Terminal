import asyncio
import logging
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.session import get_engine
from app.market_data.engine import market_data_engine
from app.market_data.schemas import MarketTick

logger = logging.getLogger(__name__)


class MarketFeedManager:
    """Owns one feed, dynamic subscriptions and an isolated PAPER tick worker."""

    def __init__(self) -> None:
        self._task: asyncio.Task[None] | None = None
        self._stop_event: asyncio.Event | None = None
        self._broker: str | None = None
        self._symbols: list[str] = []
        self._lock = asyncio.Lock()
        self._paper_queue: asyncio.Queue[MarketTick] | None = None
        self._paper_worker_task: asyncio.Task[None] | None = None
        self._session_factory: async_sessionmaker | None = None
        self._dropped_paper_ticks = 0
        self._zerodha_token_symbols: dict[int, str] = {}
        self._shoonya_subscriptions: list[str] = []
        self._zerodha_subscription_updates: asyncio.Queue[dict[int, str]] | None = None
        self._shoonya_subscription_updates: asyncio.Queue[list[str]] | None = None

    async def start(self) -> None:
        if self._paper_worker_task and not self._paper_worker_task.done():
            return
        self._paper_queue = asyncio.Queue(maxsize=5000)
        self._session_factory = async_sessionmaker(get_engine(), expire_on_commit=False)
        market_data_engine.set_tick_handler(self._enqueue_paper_tick)
        self._paper_worker_task = asyncio.create_task(
            self._run_paper_worker(), name="paper-tick-worker"
        )

    def _enqueue_paper_tick(self, tick: MarketTick) -> None:
        if self._paper_queue is None:
            return
        if self._paper_queue.full():
            try:
                self._paper_queue.get_nowait()
                self._paper_queue.task_done()
                self._dropped_paper_ticks += 1
                if self._dropped_paper_ticks % 100 == 1:
                    logger.warning(
                        "PAPER tick queue overloaded; dropped_ticks=%s",
                        self._dropped_paper_ticks,
                    )
            except asyncio.QueueEmpty:
                pass
        self._paper_queue.put_nowait(tick)

    async def _run_paper_worker(self) -> None:
        if self._paper_queue is None or self._session_factory is None:
            return
        from app.trading.service import process_paper_tick

        while True:
            tick = await self._paper_queue.get()
            try:
                async with self._session_factory() as db:
                    await process_paper_tick(db, tick)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("PAPER tick processing failed: symbol=%s", tick.symbol)
            finally:
                self._paper_queue.task_done()

    async def _stop_locked(self) -> None:
        if self._stop_event is not None:
            self._stop_event.set()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None
        self._stop_event = None
        self._broker = None
        self._symbols = []
        self._zerodha_token_symbols = {}
        self._shoonya_subscriptions = []
        self._zerodha_subscription_updates = None
        self._shoonya_subscription_updates = None
        await market_data_engine.stop()
        market_data_engine.disable()

    async def stop(self) -> None:
        async with self._lock:
            await self._stop_locked()

    async def shutdown(self) -> None:
        await self.stop()
        market_data_engine.set_tick_handler(None)
        if self._paper_worker_task is not None:
            self._paper_worker_task.cancel()
            try:
                await self._paper_worker_task
            except asyncio.CancelledError:
                pass
        self._paper_worker_task = None
        self._paper_queue = None
        self._session_factory = None

    async def _on_tick(self, tick: MarketTick) -> None:
        market_data_engine.publish(tick)
        self._enqueue_paper_tick(tick)

    async def _on_state(self, state: str) -> None:
        market_data_engine.set_connection_state(state)

    def _on_task_done(self, task: asyncio.Task[None]) -> None:
        if task.cancelled():
            return
        error = task.exception()
        if error is not None:
            logger.error("Market feed task failed: %s", error)
            market_data_engine.set_connection_state("ERROR")

    async def start_shoonya(
        self, user_id: str, account_id: str, access_token: str, subscriptions: list[str]
    ) -> None:
        from app.brokers.shoonya.market_data import ShoonyaMarketFeed

        async with self._lock:
            await self._stop_locked()
            market_data_engine.prepare_live_feed("SHOONYA")
            self._broker = "SHOONYA"
            self._shoonya_subscriptions = list(dict.fromkeys(subscriptions))
            self._symbols = list(self._shoonya_subscriptions)
            self._shoonya_subscription_updates = asyncio.Queue()
            self._stop_event = asyncio.Event()
            feed = ShoonyaMarketFeed(user_id, account_id, access_token)
            self._task = asyncio.create_task(
                feed.run(
                    self._shoonya_subscriptions,
                    self._on_tick,
                    self._stop_event,
                    self._on_state,
                    self._shoonya_subscription_updates,
                ),
                name="shoonya-market-feed",
            )
            self._task.add_done_callback(self._on_task_done)

    async def start_zerodha(
        self, api_key: str, access_token: str, token_symbols: dict[int, str]
    ) -> None:
        from app.brokers.zerodha.market_data import ZerodhaMarketFeed

        async with self._lock:
            await self._stop_locked()
            market_data_engine.prepare_live_feed("ZERODHA")
            self._broker = "ZERODHA"
            self._zerodha_token_symbols = dict(token_symbols)
            self._symbols = list(self._zerodha_token_symbols.values())
            self._zerodha_subscription_updates = asyncio.Queue()
            self._stop_event = asyncio.Event()
            feed = ZerodhaMarketFeed(api_key, access_token)
            self._task = asyncio.create_task(
                feed.run(
                    self._zerodha_token_symbols,
                    self._on_tick,
                    self._stop_event,
                    self._on_state,
                    self._zerodha_subscription_updates,
                ),
                name="zerodha-market-feed",
            )
            self._task.add_done_callback(self._on_task_done)

    async def subscribe_instrument(
        self, source: str, exchange: str, token: int, trading_symbol: str
    ) -> bool:
        """Add an option token to the active broker socket without restarting it."""
        async with self._lock:
            provider = source.strip().upper()
            if self._broker != provider or self._task is None or self._task.done():
                return False
            if provider == "ZERODHA":
                if token in self._zerodha_token_symbols:
                    return True
                if len(self._zerodha_token_symbols) >= 3000:
                    raise ValueError("Kite WebSocket subscription limit of 3000 reached")
                self._zerodha_token_symbols[token] = trading_symbol
                if self._zerodha_subscription_updates is None:
                    raise RuntimeError("Zerodha subscription channel is unavailable")
                self._zerodha_subscription_updates.put_nowait({token: trading_symbol})
                self._symbols.append(trading_symbol)
                return True
            if provider == "SHOONYA":
                subscription = f"{exchange}|{token}"
                if subscription in self._shoonya_subscriptions:
                    return True
                if len(self._shoonya_subscriptions) >= 250:
                    raise ValueError("Shoonya WebSocket subscription limit of 250 reached")
                self._shoonya_subscriptions.append(subscription)
                if self._shoonya_subscription_updates is None:
                    raise RuntimeError("Shoonya subscription channel is unavailable")
                self._shoonya_subscription_updates.put_nowait([subscription])
                self._symbols.append(subscription)
                return True
            return False

    def status(self) -> dict[str, object]:
        base = market_data_engine.status()
        now = datetime.now(UTC)
        if (
            base.mode == "LIVE"
            and base.last_tick_at is not None
            and (now - base.last_tick_at).total_seconds() > 15
        ):
            base = base.model_copy(update={"ready": False, "connection_state": "STALE"})
        return {
            **base.model_dump(mode="json"),
            "broker": self._broker,
            "subscriptions": len(self._symbols),
            # These are public instrument identifiers, not credentials. Returning
            # them lets the dashboard restore the active broker form after reload.
            "subscription_mappings": [
                {"token": token, "symbol": symbol}
                for token, symbol in sorted(self._zerodha_token_symbols.items())
            ],
            "shoonya_subscriptions": list(self._shoonya_subscriptions),
            "task_running": self._task is not None and not self._task.done(),
            "paper_worker_running": (
                self._paper_worker_task is not None
                and not self._paper_worker_task.done()
            ),
            "dropped_paper_ticks": self._dropped_paper_ticks,
        }


market_feed_manager = MarketFeedManager()
