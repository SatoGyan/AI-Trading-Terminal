from fastapi import APIRouter

from app.market_data.engine import market_data_engine
from app.market_data.schemas import MarketDataStatus, MarketSnapshotResponse

router = APIRouter(prefix="/market", tags=["market-data"])


@router.get("/status", response_model=MarketDataStatus)
async def market_data_status() -> MarketDataStatus:
    return market_data_engine.status()


@router.get("/snapshot", response_model=MarketSnapshotResponse)
async def market_data_snapshot() -> MarketSnapshotResponse:
    return market_data_engine.snapshot()
