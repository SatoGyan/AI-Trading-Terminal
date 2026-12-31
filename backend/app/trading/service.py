from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models.paper_trade import PaperTrade
from app.market_data.schemas import MarketTick
from app.risk.engine import RiskEngine
from app.risk.schemas import RiskConfig, RiskDecision, RiskRequest
from app.trading.schemas import PaperTradeOpenRequest

IST = ZoneInfo("Asia/Kolkata")
MONEY = Decimal("0.01")


def _money(value: Decimal | float | int) -> Decimal:
    return Decimal(str(value)).quantize(MONEY, rounding=ROUND_HALF_UP)


def _session_date(now: datetime | None = None) -> date:
    return (now or datetime.now(UTC)).astimezone(IST).date()


def _risk_config() -> RiskConfig:
    settings = get_settings()
    return RiskConfig(
        risk_per_trade_pct=settings.paper_risk_per_trade_pct,
        max_trade_risk_amount=settings.paper_max_trade_risk_amount,
        max_daily_loss_amount=settings.paper_max_daily_loss_amount,
        max_capital_allocation_pct=settings.paper_max_capital_allocation_pct,
        max_open_positions=settings.paper_max_open_positions,
        max_trades_per_day=settings.paper_max_trades_per_day,
        max_lots_per_trade=settings.paper_max_lots_per_trade,
    )


async def _locked_risk_snapshot(db: AsyncSession, day: date) -> dict[str, Decimal | int]:
    # A transaction-scoped PostgreSQL advisory lock prevents simultaneous paper
    # entries from both passing the same daily-risk and capital checks.
    await db.execute(text("SELECT pg_advisory_xact_lock(741258963)"))

    settings = get_settings()
    start_capital = _money(settings.paper_starting_capital)
    closed_realized_result = await db.execute(
        select(func.coalesce(func.sum(PaperTrade.realized_pnl), 0)).where(
            PaperTrade.status == "CLOSED"
        )
    )
    realized_lifetime = _money(closed_realized_result.scalar_one())
    today_rows_result = await db.execute(
        select(PaperTrade).where(PaperTrade.trade_date == day)
    )
    today_rows = list(today_rows_result.scalars().all())
    open_rows_result = await db.execute(
        select(PaperTrade).where(PaperTrade.status == "OPEN")
    )
    open_rows = list(open_rows_result.scalars().all())
    daily_realized = sum(
        (Decimal(row.realized_pnl) for row in today_rows if row.status == "CLOSED"),
        Decimal("0"),
    )
    daily_unrealized = sum(
        (Decimal(row.unrealized_pnl) for row in open_rows),
        Decimal("0"),
    )
    reserved = sum((Decimal(row.capital_required) for row in open_rows), Decimal("0"))
    all_open_count_result = await db.execute(
        select(func.count()).select_from(PaperTrade).where(PaperTrade.status == "OPEN")
    )
    open_count = int(all_open_count_result.scalar_one())
    equity = start_capital + realized_lifetime + daily_unrealized
    available = start_capital + realized_lifetime - reserved
    return {
        "starting_capital": start_capital,
        "equity": max(Decimal("0"), equity),
        "available": max(Decimal("0"), available),
        "reserved": reserved,
        "daily_net": daily_realized + daily_unrealized,
        "daily_realized": daily_realized,
        "daily_unrealized": daily_unrealized,
        "open_count": open_count,
        "today_trade_count": len(today_rows),
    }


async def open_paper_trade(
    db: AsyncSession,
    payload: PaperTradeOpenRequest,
) -> tuple[bool, RiskDecision, PaperTrade | None]:
    day = _session_date()
    snapshot = await _locked_risk_snapshot(db, day)
    account_equity = float(snapshot["equity"])
    available_capital = float(snapshot["available"])
    if account_equity <= 0 or available_capital <= 0:
        decision = RiskDecision(approved=False, reason="PAPER_CAPITAL_EXHAUSTED")
        return False, decision, None

    risk_engine = RiskEngine(_risk_config())
    decision = risk_engine.evaluate(
        RiskRequest(
            account_equity=account_equity,
            available_capital=available_capital,
            entry_price=float(payload.entry_price),
            stop_price=float(payload.stop_loss),
            lot_size=payload.lot_size,
            ai_confidence=payload.ai_confidence,
            realized_daily_pnl=float(snapshot["daily_net"]),
            open_positions=int(snapshot["open_count"]),
            trades_taken_today=int(snapshot["today_trade_count"]),
        )
    )
    if not decision.approved:
        await db.rollback()
        return False, decision, None

    trade = PaperTrade(
        trade_date=day,
        mode="PAPER",
        source=payload.source,
        symbol=payload.symbol,
        underlying=payload.underlying,
        instrument_token=payload.instrument_token,
        strategy_id=payload.strategy_id,
        side=payload.side,
        entry_price=payload.entry_price,
        current_price=payload.entry_price,
        stop_loss=payload.stop_loss,
        target_price=payload.target_price,
        lot_size=payload.lot_size,
        lots=decision.lots,
        quantity=decision.quantity,
        risk_budget=_money(decision.risk_budget),
        estimated_max_loss=_money(decision.estimated_max_loss),
        capital_required=_money(decision.capital_required),
        unrealized_pnl=Decimal("0"),
        realized_pnl=Decimal("0"),
        status="OPEN",
        signal_key=payload.signal_key,
    )
    db.add(trade)
    try:
        await db.commit()
    except Exception:
        await db.rollback()
        raise
    await db.refresh(trade)
    return True, decision, trade


async def close_paper_trade(
    db: AsyncSession,
    trade_id,
    exit_price: Decimal,
    reason: str = "MANUAL",
) -> PaperTrade | None:
    await db.execute(text("SELECT pg_advisory_xact_lock(741258963)"))
    result = await db.execute(
        select(PaperTrade).where(PaperTrade.id == trade_id).with_for_update()
    )
    trade = result.scalar_one_or_none()
    if trade is None or trade.status != "OPEN":
        await db.rollback()
        return None
    pnl = _money((exit_price - trade.entry_price) * trade.quantity)
    trade.current_price = exit_price
    trade.exit_price = exit_price
    trade.realized_pnl = pnl
    trade.unrealized_pnl = Decimal("0")
    trade.status = "CLOSED"
    trade.exit_reason = reason
    trade.closed_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(trade)
    return trade


async def process_paper_tick(db: AsyncSession, tick: MarketTick) -> int:
    if tick.last_price <= 0:
        return 0
    result = await db.execute(
        select(PaperTrade)
        .where(
            PaperTrade.status == "OPEN",
            PaperTrade.symbol == tick.symbol,
            PaperTrade.source == tick.source,
        )
        .with_for_update()
    )
    trades = list(result.scalars().all())
    if not trades:
        return 0

    price = Decimal(str(tick.last_price))
    now = datetime.now(UTC)
    for trade in trades:
        pnl = _money((price - trade.entry_price) * trade.quantity)
        trade.current_price = price
        trade.unrealized_pnl = pnl
        if price <= trade.stop_loss:
            trade.status = "CLOSED"
            trade.exit_price = price
            trade.exit_reason = "STOP_LOSS"
        elif price >= trade.target_price:
            trade.status = "CLOSED"
            trade.exit_price = price
            trade.exit_reason = "TARGET"
        if trade.status == "CLOSED":
            trade.realized_pnl = pnl
            trade.unrealized_pnl = Decimal("0")
            trade.closed_at = now
    await db.commit()
    return len(trades)


async def list_paper_trades(
    db: AsyncSession,
    status: str | None = None,
    limit: int = 100,
) -> list[PaperTrade]:
    query = select(PaperTrade).order_by(PaperTrade.created_at.desc()).limit(limit)
    if status is not None:
        query = query.where(PaperTrade.status == status)
    result = await db.execute(query)
    return list(result.scalars().all())


async def paper_account_summary(db: AsyncSession) -> dict[str, Decimal | int]:
    day = _session_date()
    snapshot = await _locked_risk_snapshot(db, day)
    settings = get_settings()
    lifetime_result = await db.execute(
        select(func.coalesce(func.sum(PaperTrade.realized_pnl), 0)).where(
            PaperTrade.status == "CLOSED"
        )
    )
    lifetime_realized = _money(lifetime_result.scalar_one())
    return {
        "starting_capital": snapshot["starting_capital"],
        "account_equity": _money(snapshot["equity"]),
        "available_capital": _money(snapshot["available"]),
        "reserved_capital": _money(snapshot["reserved"]),
        "realized_pnl": lifetime_realized,
        "unrealized_pnl": _money(snapshot["daily_unrealized"]),
        "daily_net_pnl": _money(snapshot["daily_net"]),
        "open_positions": int(snapshot["open_count"]),
        "trades_taken_today": int(snapshot["today_trade_count"]),
        "max_trades_per_day": settings.paper_max_trades_per_day,
        "max_daily_loss": _money(settings.paper_max_daily_loss_amount),
    }
