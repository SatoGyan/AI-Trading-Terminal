import logging
from datetime import UTC, datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.settings import require_admin
from app.core.config import get_settings
from app.db.models.broker_session import BrokerSession
from app.db.models.instrument import Instrument
from app.db.session import get_db
from app.instruments.schemas import (
    InstrumentSearchItem,
    InstrumentSearchResponse,
    InstrumentSyncResponse,
)
from app.instruments.service import (
    INDEX_UNDERLYINGS,
    sync_instrument_master,
    zerodha_fno_feed_mappings,
)
from app.services.broker_session_service import load_active_broker_token

logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")

router = APIRouter(prefix="/instruments", tags=["instruments"])
DbSession = Annotated[AsyncSession, Depends(get_db)]


async def _latest_active_session(db: AsyncSession, broker: str) -> BrokerSession:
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
            detail=f"No active {broker} session. Connect broker first.",
        )
    return session


@router.get("/search", response_model=InstrumentSearchResponse)
async def search_instruments(
    db: DbSession,
    source: Literal["ZERODHA"] = Query(default="ZERODHA"),
    underlying: str | None = Query(default=None, min_length=1, max_length=255),
    instrument_type: str | None = Query(default=None, min_length=1, max_length=20),
    exchange: str | None = Query(default=None, min_length=1, max_length=10),
    query: str | None = Query(default=None, min_length=1, max_length=80),
    limit: int = Query(default=100, ge=1, le=500),
) -> InstrumentSearchResponse:
    statement = select(Instrument).where(Instrument.source == source)
    count_statement = (
        select(func.count())
        .select_from(Instrument)
        .where(Instrument.source == source)
    )

    if underlying:
        condition = Instrument.underlying == underlying.strip().upper()
        statement = statement.where(condition)
        count_statement = count_statement.where(condition)
    if instrument_type:
        condition = Instrument.instrument_type == instrument_type.strip().upper()
        statement = statement.where(condition)
        count_statement = count_statement.where(condition)
    if exchange:
        condition = Instrument.exchange == exchange.strip().upper()
        statement = statement.where(condition)
        count_statement = count_statement.where(condition)
    if query:
        search_pattern = f"%{query.strip()}%"
        condition = Instrument.trading_symbol.ilike(search_pattern)
        statement = statement.where(condition)
        count_statement = count_statement.where(condition)

    total = int((await db.execute(count_statement)).scalar_one())
    statement = (
        statement.order_by(
            Instrument.expiry.asc().nulls_last(),
            Instrument.strike.asc().nulls_last(),
            Instrument.trading_symbol.asc(),
        )
        .limit(limit)
    )
    rows = list((await db.execute(statement)).scalars().all())
    return InstrumentSearchResponse(
        items=[InstrumentSearchItem.model_validate(row) for row in rows],
        total=total,
    )


@router.get(
    "/feed-defaults",
    dependencies=[Depends(require_admin)],
)
async def get_instrument_feed_defaults(
    db: DbSession,
    source: Literal["ZERODHA"] = Query(default="ZERODHA"),
) -> dict[str, object]:
    session_date = datetime.now(IST).date()
    underlying_result = await db.execute(
        select(Instrument.underlying)
        .where(
            Instrument.source == "ZERODHA",
            Instrument.exchange == "NFO",
            Instrument.instrument_type.in_(("CE", "PE")),
            Instrument.expiry >= session_date,
        )
        .distinct()
    )
    fno_underlyings = {
        str(value).strip().upper()
        for (value,) in underlying_result.all()
        if value and str(value).strip()
    }

    index_result = await db.execute(
        select(Instrument).where(
            Instrument.source == "ZERODHA",
            Instrument.exchange == "NSE",
            Instrument.segment == "INDICES",
        )
    )
    index_rows = list(index_result.scalars().all())

    equity_underlyings = sorted(fno_underlyings - INDEX_UNDERLYINGS)
    equity_rows = []
    if equity_underlyings:
        equity_result = await db.execute(
            select(Instrument).where(
                Instrument.source == "ZERODHA",
                Instrument.exchange == "NSE",
                Instrument.instrument_type == "EQ",
                Instrument.trading_symbol.in_(equity_underlyings),
            )
        )
        equity_rows = list(equity_result.scalars().all())

    mappings, missing = zerodha_fno_feed_mappings(
        index_rows, equity_rows, fno_underlyings
    )
    mapped_underlyings = {
        str(item["underlying"])
        for item in mappings
        if item.get("underlying")
    } & fno_underlyings
    missing_indices = sorted(
        (fno_underlyings & INDEX_UNDERLYINGS) - mapped_underlyings
    )
    missing_equities = sorted(
        (fno_underlyings - INDEX_UNDERLYINGS) - mapped_underlyings
    )
    mapped_fno_count = len(mapped_underlyings)
    return {
        "source": "ZERODHA",
        "items": mappings,
        "ready": bool(fno_underlyings) and bool(mappings) and not missing,
        "index_count": len(fno_underlyings & INDEX_UNDERLYINGS) - len(missing_indices),
        "fno_universe_count": len(fno_underlyings),
        "mapped_fno_count": mapped_fno_count,
        "missing_fno_underlyings": missing,
        "missing_indices": missing_indices,
        "missing_equities": missing_equities,
        "message": (
            "No current NFO option underlyings found. Sync the Zerodha NFO instrument master."
            if not fno_underlyings
            else (
                f"Loaded {mapped_fno_count} of {len(fno_underlyings)} F&O underlyings "
                f"from the synced Kite master. {len(missing)} mappings are missing."
            )
        ),
    }


@router.post(
    "/sync/zerodha",
    response_model=InstrumentSyncResponse,
    dependencies=[Depends(require_admin)],
)
async def sync_zerodha_instruments(db: DbSession) -> InstrumentSyncResponse:
    session = await _latest_active_session(db, "ZERODHA")
    settings = get_settings()
    if not settings.zerodha_api_key:
        raise HTTPException(status_code=503, detail="Zerodha API key is not configured")
    try:
        token = await load_active_broker_token(
            db, "ZERODHA", session.broker_user_id
        )
        if token is None:
            raise HTTPException(status_code=401, detail="Zerodha session expired")
        result = await sync_instrument_master(
            db,
            source="ZERODHA",
            access_token=token.get_secret_value(),
            broker_api_key=settings.zerodha_api_key,
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Zerodha instrument master sync failed")
        raise HTTPException(
            status_code=503,
            detail="Zerodha instrument master sync failed. Check the backend terminal logs.",
        ) from exc
    return InstrumentSyncResponse(**result)
