import logging
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.settings import require_admin
from app.db.session import get_db
from app.trading.schemas import (
    PaperAccountSummary,
    PaperTradeCloseRequest,
    PaperTradeListResponse,
    PaperTradeOpenRequest,
    PaperTradeOpenResponse,
    PaperTradeResponse,
)
from app.trading.service import (
    close_paper_trade,
    list_paper_trades,
    open_paper_trade,
    paper_account_summary,
)

logger = logging.getLogger(__name__)
router = APIRouter(
    prefix="/paper",
    tags=["paper-trading"],
    dependencies=[Depends(require_admin)],
)
DbSession = Annotated[AsyncSession, Depends(get_db)]


@router.get("/summary", response_model=PaperAccountSummary)
async def get_paper_summary(db: DbSession) -> PaperAccountSummary:
    return PaperAccountSummary(**(await paper_account_summary(db)))


@router.get("/trades", response_model=PaperTradeListResponse)
async def get_paper_trades(
    db: DbSession,
    status: Literal["OPEN", "CLOSED"] | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
) -> PaperTradeListResponse:
    items = await list_paper_trades(db, status=status, limit=limit)
    return PaperTradeListResponse(items=[PaperTradeResponse.model_validate(item) for item in items])


@router.post("/trades", response_model=PaperTradeOpenResponse)
async def create_paper_trade(
    payload: PaperTradeOpenRequest,
    db: DbSession,
) -> PaperTradeOpenResponse:
    try:
        accepted, decision, trade = await open_paper_trade(db, payload)
    except IntegrityError as exc:
        await db.rollback()
        logger.info("Duplicate or conflicting PAPER trade request")
        raise HTTPException(
            status_code=409,
            detail=(
                "A trade with this signal key already exists or a database constraint "
                "rejected it"
            ),
        ) from exc
    except Exception as exc:
        await db.rollback()
        logger.exception("PAPER trade request failed")
        raise HTTPException(status_code=503, detail="PAPER trade could not be saved") from exc
    return PaperTradeOpenResponse(
        accepted=accepted,
        decision=decision,
        trade=PaperTradeResponse.model_validate(trade) if trade else None,
    )


@router.post("/trades/{trade_id}/close", response_model=PaperTradeResponse)
async def close_trade(
    trade_id: UUID,
    payload: PaperTradeCloseRequest,
    db: DbSession,
) -> PaperTradeResponse:
    trade = await close_paper_trade(
        db,
        trade_id,
        payload.exit_price,
        reason=payload.reason,
    )
    if trade is None:
        raise HTTPException(status_code=404, detail="Open PAPER trade not found")
    return PaperTradeResponse.model_validate(trade)
