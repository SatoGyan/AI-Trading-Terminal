import asyncio
import json
import struct
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode

from websockets.asyncio.client import connect

from app.market_data.schemas import MarketTick

ZERODHA_WS_URL = "wss://ws.kite.trade"
TickHandler = Callable[[MarketTick], Awaitable[None]]
StateHandler = Callable[[str], Awaitable[None]]


def _int32(packet: bytes, offset: int) -> int:
    return struct.unpack_from(">i", packet, offset)[0]


def _price(value: int) -> float:
    return value / 100.0


def parse_kite_binary_message(
    message: bytes,
    token_symbols: dict[int, str],
) -> list[MarketTick]:
    """Parse Kite index, quote and full packets; discard packets without a valid LTP."""
    if len(message) <= 1:
        return []
    if len(message) < 2:
        raise ValueError("Invalid Kite WebSocket frame")
    packet_count = struct.unpack_from(">H", message, 0)[0]
    offset = 2
    ticks: list[MarketTick] = []

    for _ in range(packet_count):
        if offset + 2 > len(message):
            raise ValueError("Truncated Kite packet length")
        packet_length = struct.unpack_from(">H", message, offset)[0]
        offset += 2
        end = offset + packet_length
        if packet_length not in {8, 28, 32, 44, 184} or end > len(message):
            raise ValueError("Invalid Kite quote packet size")
        packet = message[offset:end]
        offset = end

        token = _int32(packet, 0)
        symbol = token_symbols.get(token)
        if not symbol:
            continue

        last_price = _price(_int32(packet, 4))
        if packet_length == 8 or last_price <= 0:
            continue

        if packet_length in {28, 32}:
            high_price = _price(_int32(packet, 8))
            low_price = _price(_int32(packet, 12))
            open_price = _price(_int32(packet, 16))
            close_price = _price(_int32(packet, 20))
            timestamp = (
                datetime.fromtimestamp(_int32(packet, 28), UTC)
                if packet_length == 32 and _int32(packet, 28) > 0
                else datetime.now(UTC)
            )
            volume = 0
        else:
            volume = _int32(packet, 16)
            open_price = _price(_int32(packet, 28))
            high_price = _price(_int32(packet, 32))
            low_price = _price(_int32(packet, 36))
            close_price = _price(_int32(packet, 40))
            exchange_time = _int32(packet, 60) if packet_length == 184 else 0
            timestamp = (
                datetime.fromtimestamp(exchange_time, UTC)
                if exchange_time > 0
                else datetime.now(UTC)
            )

        change = last_price - close_price
        ticks.append(
            MarketTick(
                symbol=symbol,
                display_name=symbol,
                last_price=last_price,
                open_price=open_price,
                high_price=high_price,
                low_price=low_price,
                previous_close=close_price,
                change=round(change, 4),
                change_percent=round((change / close_price) * 100, 4)
                if close_price
                else 0.0,
                volume=volume,
                timestamp=timestamp,
                source="ZERODHA",
            )
        )

    if offset != len(message):
        raise ValueError("Kite WebSocket frame contains trailing bytes")
    return ticks


class ZerodhaMarketFeed:
    """One multiplexed Kite WebSocket with reconnects and live token additions."""

    def __init__(
        self,
        api_key: str,
        access_token: str,
        reconnect_min_seconds: float = 1.0,
        reconnect_max_seconds: float = 30.0,
    ) -> None:
        if not api_key.strip() or not access_token.strip():
            raise ValueError("Zerodha API key and access token are required")
        self.api_key = api_key
        self.access_token = access_token
        self.reconnect_min_seconds = reconnect_min_seconds
        self.reconnect_max_seconds = reconnect_max_seconds

    async def run(
        self,
        token_symbols: dict[int, str],
        on_tick: TickHandler,
        stop_event: asyncio.Event,
        on_state: StateHandler,
        subscription_updates: asyncio.Queue[dict[int, str]] | None = None,
    ) -> None:
        if not token_symbols:
            raise ValueError("At least one Kite instrument token is required")
        if len(token_symbols) > 3000:
            raise ValueError("Kite WebSocket supports a maximum of 3000 instruments per connection")
        query = urlencode({"api_key": self.api_key, "access_token": self.access_token})
        url = f"{ZERODHA_WS_URL}?{query}"
        backoff = self.reconnect_min_seconds

        while not stop_event.is_set():
            try:
                async with connect(
                    url,
                    ping_interval=20,
                    ping_timeout=20,
                    close_timeout=5,
                    max_size=2**20,
                ) as socket:
                    subscribed = set(token_symbols)
                    await socket.send(json.dumps({"a": "subscribe", "v": list(subscribed)}))
                    await socket.send(json.dumps({"a": "mode", "v": ["full", list(subscribed)]}))
                    await on_state("CONNECTED")
                    backoff = self.reconnect_min_seconds
                    while not stop_event.is_set():
                        if subscription_updates is not None:
                            additions: dict[int, str] = {}
                            while True:
                                try:
                                    update = subscription_updates.get_nowait()
                                except asyncio.QueueEmpty:
                                    break
                                additions.update(update)
                                subscription_updates.task_done()
                            new_tokens = {
                                token: symbol for token, symbol in additions.items()
                                if token not in subscribed
                            }
                            if new_tokens:
                                if len(subscribed) + len(new_tokens) > 3000:
                                    raise RuntimeError(
                                        "Kite WebSocket subscription limit of "
                                        "3000 instruments reached"
                                    )
                                token_symbols.update(new_tokens)
                                token_list = list(new_tokens)
                                await socket.send(json.dumps({"a": "subscribe", "v": token_list}))
                                await socket.send(
                                    json.dumps({"a": "mode", "v": ["full", token_list]})
                                )
                                subscribed.update(new_tokens)

                        try:
                            message = await asyncio.wait_for(socket.recv(), timeout=0.5)
                        except TimeoutError:
                            continue
                        if isinstance(message, str):
                            try:
                                payload: Any = json.loads(message)
                            except json.JSONDecodeError:
                                continue
                            if isinstance(payload, dict) and payload.get("type") == "error":
                                raise RuntimeError("Kite market-data stream returned an error")
                            continue
                        for tick in parse_kite_binary_message(message, token_symbols):
                            await on_tick(tick)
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
