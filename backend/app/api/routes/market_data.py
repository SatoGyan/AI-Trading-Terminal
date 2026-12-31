from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.settings import require_admin
from app.core.config import get_settings
from app.db.models.broker_session import BrokerSession
from app.db.session import get_db
from app.market_data.manager import market_feed_manager
from app.market_data.schemas import (
    MarketSnapshotResponse,
    ShoonyaMarketConnectRequest,
    ZerodhaMarketConnectRequest,
)
from app.services.broker_session_service import load_active_broker_token

router = APIRouter(prefix="/market", tags=["market-data"])
DbSession = Annotated[AsyncSession, Depends(get_db)]


@router.get("/status")
async def market_data_status() -> dict[str, object]:
    return market_feed_manager.status()


@router.get("/snapshot", response_model=MarketSnapshotResponse)
async def market_data_snapshot() -> MarketSnapshotResponse:
    from app.market_data.engine import market_data_engine

    return market_data_engine.snapshot()


async def _active_session(db: AsyncSession, broker: str) -> BrokerSession:
    result = await db.execute(
        select(BrokerSession)
        .where(
            BrokerSession.broker == broker,
            BrokerSession.status == "ACTIVE",
            BrokerSession.expires_at > datetime.now(UTC),
        )
        .order_by(BrokerSession.created_at.desc())
        .limit(1)
    )
    session = result.scalar_one_or_none()
    if session is None:
        raise HTTPException(
            status_code=409,
            detail=f"No active {broker} OAuth session. Connect broker first.",
        )
    return session


@router.post("/connect/shoonya", dependencies=[Depends(require_admin)])
async def connect_shoonya_market_feed(
    payload: ShoonyaMarketConnectRequest,
    db: DbSession,
) -> dict[str, object]:
    session = await _active_session(db, "SHOONYA")
    try:
        token = await load_active_broker_token(
            db, "SHOONYA", session.broker_user_id
        )
        if token is None:
            raise HTTPException(status_code=401, detail="Shoonya session expired")
        await market_feed_manager.start_shoonya(
            user_id=session.broker_user_id,
            account_id=session.account_id or session.broker_user_id,
            access_token=token.get_secret_value(),
            subscriptions=payload.subscriptions,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=503, detail="Shoonya market feed could not be started"
        ) from exc
    return market_feed_manager.status()


@router.post("/connect/zerodha", dependencies=[Depends(require_admin)])
async def connect_zerodha_market_feed(
    payload: ZerodhaMarketConnectRequest,
    db: DbSession,
) -> dict[str, object]:
    session = await _active_session(db, "ZERODHA")
    settings = get_settings()
    if not settings.zerodha_api_key:
        raise HTTPException(status_code=503, detail="Zerodha API key is not configured")
    try:
        token = await load_active_broker_token(
            db, "ZERODHA", session.broker_user_id
        )
        if token is None:
            raise HTTPException(status_code=401, detail="Zerodha session expired")
        await market_feed_manager.start_zerodha(
            api_key=settings.zerodha_api_key,
            access_token=token.get_secret_value(),
            token_symbols=payload.token_symbols,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=503, detail="Zerodha market feed could not be started"
        ) from exc
    return market_feed_manager.status()


@router.post("/disconnect", dependencies=[Depends(require_admin)])
async def disconnect_market_feed() -> dict[str, str]:
    await market_feed_manager.stop()
    return {"status": "disconnected"}
