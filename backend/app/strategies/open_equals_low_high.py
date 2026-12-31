from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from app.strategies.schemas import OptionContract, StrategySignal, UnderlyingSnapshot

IST = ZoneInfo("Asia/Kolkata")


class OpenEqualsLowHighStrategy:
    """Open=Low -> CE; Open=High -> PE, with one signal per India session day."""

    strategy_id = "OPEN_EQUALS_LOW_HIGH"

    def __init__(
        self,
        stop_points: float = 20.0,
        target_points: float = 40.0,
        minimum_volume: int = 0,
    ) -> None:
        if stop_points <= 0 or target_points <= 0:
            raise ValueError("Stop and target points must be positive")
        if minimum_volume < 0:
            raise ValueError("minimum_volume cannot be negative")
        self.stop_points = stop_points
        self.target_points = target_points
        self.minimum_volume = minimum_volume
        self._emitted: set[tuple[str, date]] = set()

    @staticmethod
    def _select_option(
        underlying: str,
        price: float,
        option_type: str,
        contracts: list[OptionContract],
        session_date: date,
    ) -> OptionContract | None:
        eligible = [
            contract
            for contract in contracts
            if contract.underlying.upper() == underlying.upper()
            and contract.option_type == option_type
            and contract.expiry >= session_date
        ]
        if not eligible:
            return None
        nearest_expiry = min(contract.expiry for contract in eligible)
        expiry_contracts = [c for c in eligible if c.expiry == nearest_expiry]
        return min(expiry_contracts, key=lambda c: abs(c.strike - price))

    def evaluate(
        self,
        snapshot: UnderlyingSnapshot,
        contracts: list[OptionContract] | None = None,
    ) -> StrategySignal | None:
        timestamp = snapshot.timestamp
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            timestamp = timestamp.replace(tzinfo=UTC)
        session_date = timestamp.astimezone(IST).date()
        key = (snapshot.symbol.upper(), session_date)
        if key in self._emitted or snapshot.volume < self.minimum_volume:
            return None

        tolerance = snapshot.tick_size / 2
        is_open_low = abs(snapshot.open_price - snapshot.low_price) <= tolerance
        is_open_high = abs(snapshot.open_price - snapshot.high_price) <= tolerance
        # A flat bar that satisfies both patterns is ambiguous and is ignored.
        if is_open_low == is_open_high:
            return None

        if is_open_low:
            if snapshot.last_price < snapshot.open_price:
                return None
            side = "BUY_CE"
            option_type = "CE"
            stop_price = snapshot.last_price - self.stop_points
            target_price = snapshot.last_price + self.target_points
            reason = "OPEN_EQUALS_LOW_BULLISH"
        else:
            if snapshot.last_price > snapshot.open_price:
                return None
            side = "BUY_PE"
            option_type = "PE"
            stop_price = snapshot.last_price + self.stop_points
            target_price = snapshot.last_price - self.target_points
            reason = "OPEN_EQUALS_HIGH_BEARISH"

        option = self._select_option(
            snapshot.symbol, snapshot.last_price, option_type, contracts or [], session_date
        )
        if option is None:
            return None
        self._emitted.add(key)
        return StrategySignal(
            strategy_id=self.strategy_id,
            underlying=snapshot.symbol,
            side=side,
            option=option,
            underlying_price=snapshot.last_price,
            trigger_price=snapshot.last_price,
            underlying_stop_price=stop_price,
            underlying_target_price=target_price,
            reason=reason,
            created_at=datetime.now(UTC),
        )
