import asyncio
import json
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from websockets.asyncio.client import connect

from app.market_data.schemas import MarketTick

SHOONYA_WS_URL = "wss://api.shoonya.com/NorenWSAPI/"
TickHandler = Callable[[MarketTick], Awaitable[None]]
StateHandler = Callable[[str], Awaitable[None]]


def _number(payload: dict[str, Any], key: str, default: float = 0.0) -> float:
    value = payload.get(key)
    try:
        return float(value) if value not in (None, "") else default
    except (TypeError, ValueError):
        return default


def _integer(payload: dict[str, Any], key: str, default: int = 0) -> int:
    value = payload.get(key)
    try:
        return int(float(value)) if value not in (None, "") else default
    except (TypeError, ValueError):
        return default


class ShoonyaTickParser:
    """Merges full tk snapshots and partial tf updates into a normalized tick cache."""

    def __init__(self) -> None:
        self._state: dict[str, dict[str, Any]] = {}

    def parse(self, message: str | bytes) -> MarketTick | None:
        try:
            payload = json.loads(message.decode("utf-8") if isinstance(message, bytes) else message)
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None
        if not isinstance(payload, dict) or payload.get("t") not in {"tk", "tf"}:
            return None

        exchange = str(payload.get("e") or "")
        token = str(payload.get("tk") or "")
        if not exchange or not token:
            return None
        key = f"{exchange}|{token}"
        merged = self._state.setdefault(key, {})
        merged.update(payload)

        last_price = _number(merged, "lp")
        if last_price <= 0:
            return None
        open_price = _number(merged, "o")
        high_price = _number(merged, "h", last_price)
        low_price = _number(merged, "l", last_price)
        close_price = _number(merged, "c", open_price or last_price)
        raw_time = _integer(merged, "ft")
        timestamp = (
            datetime.fromtimestamp(raw_time, UTC)
            if raw_time > 0
            else datetime.now(UTC)
        )
        display_name = str(merged.get("ts") or f"{exchange}:{token}")
        symbol = f"{exchange}:{token}"
        change = last_price - close_price
        change_percent = _number(merged, "pc", 0.0)

        return MarketTick(
            symbol=symbol,
            display_name=display_name,
            last_price=last_price,
            open_price=open_price or last_price,
            high_price=high_price,
            low_price=low_price,
            previous_close=close_price,
            change=round(change, 4),
            change_percent=round(change_percent, 4),
            volume=_integer(merged, "v"),
            timestamp=timestamp,
            source="SHOONYA",
        )


class ShoonyaMarketFeed:
    """One multiplexed Shoonya WebSocket with safe handshake and dynamic subscriptions."""

    def __init__(
        self,
        user_id: str,
        account_id: str,
        access_token: str,
        reconnect_min_seconds: float = 1.0,
        reconnect_max_seconds: float = 30.0,
        handshake_timeout_seconds: float = 10.0,
    ) -> None:
        if not all(value.strip() for value in (user_id, account_id, access_token)):
            raise ValueError("Shoonya user, account and access token are required")
        self.user_id = user_id
        self.account_id = account_id
        self.access_token = access_token
        self.reconnect_min_seconds = reconnect_min_seconds
        self.reconnect_max_seconds = reconnect_max_seconds
        self.handshake_timeout_seconds = handshake_timeout_seconds

    async def run(
        self,
        subscriptions: list[str],
        on_tick: TickHandler,
        stop_event: asyncio.Event,
        on_state: StateHandler,
        subscription_updates: asyncio.Queue[list[str]] | None = None,
    ) -> None:
        if not subscriptions:
            raise ValueError("At least one EXCHANGE|TOKEN subscription is required")
        if any("|" not in item for item in subscriptions):
            raise ValueError("Shoonya subscriptions must use EXCHANGE|TOKEN")
        backoff = self.reconnect_min_seconds

        while not stop_event.is_set():
            try:
                await self._run_connection(
                    subscriptions, on_tick, stop_event, on_state, subscription_updates
                )
                if not stop_event.is_set():
                    await on_state("CONNECTING")
                    try:
                        await asyncio.wait_for(stop_event.wait(), timeout=backoff)
                    except TimeoutError:
                        pass
                    backoff = min(backoff * 2, self.reconnect_max_seconds)
            except asyncio.CancelledError:
                raise
            except Exception:
                if stop_event.is_set():
                    break
                await on_state("CONNECTING")
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=backoff)
                except TimeoutError:
                    pass
                backoff = min(backoff * 2, self.reconnect_max_seconds)

    async def _run_connection(
        self,
        subscriptions: list[str],
        on_tick: TickHandler,
        stop_event: asyncio.Event,
        on_state: StateHandler,
        subscription_updates: asyncio.Queue[list[str]] | None,
    ) -> None:
        parser = ShoonyaTickParser()
        async with connect(
            SHOONYA_WS_URL,
            ping_interval=20,
            ping_timeout=20,
            close_timeout=5,
            max_size=2**20,
        ) as socket:
            await socket.send(
                json.dumps(
                    {
                        "t": "a",
                        "uid": self.user_id,
                        "actid": self.account_id,
                        "source": "API",
                        "accesstoken": self.access_token,
                    },
                    separators=(",", ":"),
                )
            )
            raw_ack = await asyncio.wait_for(
                socket.recv(), timeout=self.handshake_timeout_seconds
            )
            try:
                ack = json.loads(raw_ack.decode() if isinstance(raw_ack, bytes) else raw_ack)
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise RuntimeError("Shoonya returned an invalid connect acknowledgment") from exc
            if not isinstance(ack, dict) or ack.get("t") != "ak" or ack.get("s") != "Ok":
                raise RuntimeError("Shoonya WebSocket authentication was rejected")

            subscribed = set(subscriptions)
            await socket.send(
                json.dumps({"t": "t", "k": "#".join(sorted(subscribed))},
                           separators=(",", ":"))
            )
            await on_state("CONNECTED")
            while not stop_event.is_set():
                if subscription_updates is not None:
                    additions: set[str] = set()
                    while True:
                        try:
                            update = subscription_updates.get_nowait()
                        except asyncio.QueueEmpty:
                            break
                        additions.update(update)
                        subscription_updates.task_done()
                    new_items = sorted(item for item in additions if item not in subscribed)
                    if new_items:
                        await socket.send(
                            json.dumps({"t": "t", "k": "#".join(new_items)},
                                       separators=(",", ":"))
                        )
                        subscribed.update(new_items)

                try:
                    raw_message = await asyncio.wait_for(socket.recv(), timeout=0.5)
                except TimeoutError:
                    continue
                tick = parser.parse(raw_message)
                if tick is not None:
                    await on_tick(tick)
