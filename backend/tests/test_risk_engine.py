from app.risk.engine import RiskEngine
from app.risk.schemas import RiskConfig, RiskRequest


def test_risk_engine_sizes_in_whole_lots_under_all_caps():
    engine = RiskEngine(
        RiskConfig(
            risk_per_trade_pct=1,
            max_trade_risk_amount=1000,
            max_daily_loss_amount=3000,
            max_capital_allocation_pct=50,
            max_open_positions=3,
            max_trades_per_day=4,
            max_lots_per_trade=5,
        )
    )
    decision = engine.evaluate(
        RiskRequest(
            account_equity=100000,
            available_capital=50000,
            entry_price=100,
            stop_price=80,
            lot_size=25,
            ai_confidence=0.5,
        )
    )
    assert decision.approved
    assert decision.lots == 2
    assert decision.quantity == 50
    assert decision.estimated_max_loss == 1000
    assert decision.capital_required == 5000


def test_risk_engine_never_exceeds_remaining_daily_loss():
    engine = RiskEngine(
        RiskConfig(
            risk_per_trade_pct=1,
            max_trade_risk_amount=5000,
            max_daily_loss_amount=1000,
            max_capital_allocation_pct=100,
        )
    )
    decision = engine.evaluate(
        RiskRequest(
            account_equity=100000,
            available_capital=100000,
            entry_price=100,
            stop_price=90,
            lot_size=10,
            realized_daily_pnl=-950,
            ai_confidence=1,
        )
    )
    assert not decision.approved
    assert decision.reason == "INSUFFICIENT_RISK_OR_CAPITAL_FOR_ONE_LOT"


def test_risk_engine_rejects_daily_loss_and_trade_count_limits():
    engine = RiskEngine(RiskConfig(max_daily_loss_amount=1000, max_trades_per_day=2))
    request = dict(
        account_equity=100000,
        available_capital=50000,
        entry_price=100,
        stop_price=90,
        lot_size=10,
    )
    daily_loss = engine.evaluate(RiskRequest(**request, realized_daily_pnl=-1000))
    trade_limit = engine.evaluate(RiskRequest(**request, trades_taken_today=2))
    assert daily_loss.reason == "MAX_DAILY_LOSS_REACHED"
    assert trade_limit.reason == "MAX_TRADES_PER_DAY_REACHED"


def test_ai_confidence_changes_size_only_within_hard_caps():
    engine = RiskEngine(
        RiskConfig(
            risk_per_trade_pct=2,
            max_trade_risk_amount=5000,
            max_daily_loss_amount=10000,
            max_capital_allocation_pct=100,
            max_lots_per_trade=10,
        )
    )
    low = engine.evaluate(
        RiskRequest(account_equity=100000, available_capital=100000, entry_price=100,
                    stop_price=90, lot_size=10, ai_confidence=0)
    )
    high = engine.evaluate(
        RiskRequest(account_equity=100000, available_capital=100000, entry_price=100,
                    stop_price=90, lot_size=10, ai_confidence=1)
    )
    assert low.approved and high.approved
    assert low.lots <= high.lots
    assert high.estimated_max_loss <= 5000
