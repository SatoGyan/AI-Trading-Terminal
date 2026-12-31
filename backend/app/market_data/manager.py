import asyncio
import logging
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.market_data.engine import market_data_engine
from app.market_data.schemas import MarketTick
from app.db.session import get_engine

logger = logging.getLogger(__name__)


class MarketFeedManager:
    """Owns the single market-data WebSocket task for the application process."""

    def __init__(self) -> None:
        self._task: asyncio.Task[None] | None = None
        self._stop_event: asyncio.Event | None = None
        self._broker: str | None = None
        self._symbols: list[str] = []
        self._lock = asyncio.Lock()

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
        await market_data_engine.stop()
        market_data_engine.disable()

    async def stop(self) -> None:
        async with self._lock:
            await self._stop_locked()

    async def _on_tick(self, tick: MarketTick) -> None:
        market_data_engine.publish(tick)
        try:
            from app.trading.service import process_paper_tick

            factory = async_sessionmaker(
                get_engine(), expire_on_commit=False
            )
            async with factory() as db:
                await process_paper_tick(db, tick)
        except Exception:
            # Market feed health must not be affected by a PAPER journal failure.
            logger.exception("Paper trade tick processing failed: symbol=%s", tick.symbol)

    async def _on_state(self, state: str) -> None:
        market_data_engine.set_connection_state(state)

    def _on_task_done(self, task: asyncio.Task[None]) -> None:
        if task.cancelled():
            return
        error = task.exception()
        if error is not None:
            market_data_engine.set_connection_state("ERROR")

    async def start_shoonya(
        self,
        user_id: str,
        account_id: str,
        access_token: str,
        subscriptions: list[str],
    ) -> None:
        from app.brokers.shoonya.market_data import ShoonyaMarketFeed

        async with self._lock:
            await self._stop_locked()
            market_data_engine.prepare_live_feed("SHOONYA")
            self._broker = "SHOONYA"
            self._symbols = subscriptions
            self._stop_event = asyncio.Event()
            feed = ShoonyaMarketFeed(user_id, account_id, access_token)
            self._task = asyncio.create_task(
                feed.run(subscriptions, self._on_tick, self._stop_event, self._on_state),
                name="shoonya-market-feed",
            )
            self._task.add_done_callback(self._on_task_done)

    async def start_zerodha(
        self,
        api_key: str,
        access_token: str,
        token_symbols: dict[int, str],
    ) -> None:
        from app.brokers.zerodha.market_data import ZerodhaMarketFeed

        async with self._lock:
            await self._stop_locked()
            market_data_engine.prepare_live_feed("ZERODHA")
            self._broker = "ZERODHA"
            self._symbols = list(token_symbols.values())
            self._stop_event = asyncio.Event()
            feed = ZerodhaMarketFeed(api_key, access_token)
            self._task = asyncio.create_task(
                feed.run(token_symbols, self._on_tick, self._stop_event, self._on_state),
                name="zerodha-market-feed",
            )
            self._task.add_done_callback(self._on_task_done)

    def status(self) -> dict[str, object]:
        base = market_data_engine.status()
        now = datetime.now(UTC)
        if (
            base.mode == "LIVE"
            and base.last_tick_at is not None
            and (now - base.last_tick_at).total_seconds() > 15
        ):
            base = base.model_copy(
                update={"ready": False, "connection_state": "STALE"}
            )
        return {
            **base.model_dump(mode="json"),
            "broker": self._broker,
            "subscriptions": len(self._symbols),
            "task_running": self._task is not None and not self._task.done(),
        }


market_feed_manager = MarketFeedManager()
