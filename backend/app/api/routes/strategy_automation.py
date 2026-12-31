from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.settings import require_admin
from app.db.models.strategy_signal import StrategySignalRecord
from app.db.session import get_db
from app.strategies.automation import automation_status, set_automation_enabled

router = APIRouter(
    prefix="/strategy/automation",
    tags=["strategy-automation"],
    dependencies=[Depends(require_admin)],
)
DbSession = Annotated[AsyncSession, Depends(get_db)]


@router.get("/status")
async def get_strategy_automation_status(db: DbSession) -> dict[str, object]:
    return await automation_status(db)


@router.post("/start")
async def start_strategy_automation(db: DbSession) -> dict[str, object]:
    state = await set_automation_enabled(db, True)
    return {
        "enabled": state.enabled,
        "status": state.status,
        "mode": "PAPER",
        "message": (
            "Strategy automation armed. It scans only during NSE market hours "
            "with a fresh live broker feed."
        ),
    }


@router.post("/stop")
async def stop_strategy_automation(db: DbSession) -> dict[str, object]:
    state = await set_automation_enabled(db, False)
    return {
        "enabled": state.enabled,
        "status": state.status,
        "mode": "PAPER",
        "message": (
            "Strategy automation paused. Existing PAPER positions remain managed "
            "by matching feed ticks."
        ),
    }


@router.get("/signals")
async def get_recent_strategy_signals(
    db: DbSession,
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, object]:
    result = await db.execute(
        select(StrategySignalRecord)
        .order_by(StrategySignalRecord.created_at.desc())
        .limit(limit)
    )
    rows = list(result.scalars().all())
    return {
        "items": [
            {
                "id": str(row.id),
                "signal_key": row.signal_key,
                "source": row.source,
                "underlying": row.underlying,
                "side": row.side,
                "option_symbol": row.option_symbol,
                "status": row.status,
                "underlying_price": str(row.underlying_price),
                "option_entry_price": (
                    str(row.option_entry_price)
                    if row.option_entry_price is not None
                    else None
                ),
                "option_stop_loss": (
                    str(row.option_stop_loss)
                    if row.option_stop_loss is not None
                    else None
                ),
                "option_target_price": (
                    str(row.option_target_price)
                    if row.option_target_price is not None
                    else None
                ),
                "risk_reason": row.risk_reason,
                "paper_trade_id": (
                    str(row.paper_trade_id) if row.paper_trade_id else None
                ),
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ]
    }
