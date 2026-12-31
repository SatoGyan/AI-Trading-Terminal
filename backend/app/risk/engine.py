from math import floor

from app.risk.schemas import RiskConfig, RiskDecision, RiskRequest


class RiskEngine:
    """Deterministic final risk gate. AI confidence can scale but never bypass limits."""

    def __init__(self, config: RiskConfig | None = None) -> None:
        self.config = config or RiskConfig()

    def evaluate(self, request: RiskRequest) -> RiskDecision:
        config = self.config
        if request.open_positions >= config.max_open_positions:
            return self._reject("MAX_OPEN_POSITIONS_REACHED")
        if request.trades_taken_today >= config.max_trades_per_day:
            return self._reject("MAX_TRADES_PER_DAY_REACHED")
        if request.realized_daily_pnl <= -config.max_daily_loss_amount:
            return self._reject("MAX_DAILY_LOSS_REACHED")

        stop_distance = abs(request.entry_price - request.stop_price)
        if stop_distance <= 0:
            return self._reject("INVALID_STOP_DISTANCE")

        remaining_daily_loss = max(
            0.0, config.max_daily_loss_amount + request.realized_daily_pnl
        )
        base_risk_budget = min(
            request.account_equity * (config.risk_per_trade_pct / 100),
            config.max_trade_risk_amount,
            remaining_daily_loss,
        )
        # AI confidence is a sizing input only. It is clamped and the absolute
        # trade/daily/capital ceilings are enforced after scaling.
        ai_multiplier = 0.5 + request.ai_confidence
        risk_budget = min(
            base_risk_budget * ai_multiplier,
            config.max_trade_risk_amount,
            remaining_daily_loss,
        )

        risk_per_lot = stop_distance * request.lot_size
        if risk_per_lot <= 0:
            return self._reject("INVALID_LOT_RISK")

        allocation_capital = min(
            request.available_capital,
            request.account_equity * (config.max_capital_allocation_pct / 100),
        )
        capital_per_lot = request.entry_price * request.lot_size
        lots_by_risk = floor(risk_budget / risk_per_lot)
        lots_by_capital = floor(allocation_capital / capital_per_lot)
        lots = min(lots_by_risk, lots_by_capital, config.max_lots_per_trade)

        if lots < 1:
            return RiskDecision(
                approved=False,
                reason="INSUFFICIENT_RISK_OR_CAPITAL_FOR_ONE_LOT",
                risk_budget=round(risk_budget, 2),
                ai_allocation_multiplier=round(ai_multiplier, 3),
            )

        quantity = lots * request.lot_size
        estimated_loss = lots * risk_per_lot
        capital_required = lots * capital_per_lot
        if estimated_loss > remaining_daily_loss or estimated_loss > config.max_trade_risk_amount:
            return self._reject("RISK_LIMIT_EXCEEDED")

        return RiskDecision(
            approved=True,
            reason="APPROVED_BY_DETERMINISTIC_RISK_ENGINE",
            lots=lots,
            quantity=quantity,
            risk_budget=round(risk_budget, 2),
            estimated_max_loss=round(estimated_loss, 2),
            capital_required=round(capital_required, 2),
            ai_allocation_multiplier=round(ai_multiplier, 3),
        )

    @staticmethod
    def _reject(reason: str) -> RiskDecision:
        return RiskDecision(approved=False, reason=reason)
