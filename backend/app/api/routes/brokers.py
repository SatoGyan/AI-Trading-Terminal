import logging
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.settings import require_admin
from app.brokers.errors import BrokerAuthenticationError, BrokerConfigurationError
from app.brokers.oauth_state import generate_oauth_state
from app.brokers.zerodha.auth import ZerodhaAuthClient
from app.core.config import get_settings
from app.db.models.broker_session import BrokerSession
from app.db.session import get_db
from app.schemas.brokers import (
    BrokerCallbackRequest,
    BrokerCallbackResult,
    BrokerConnectionStatus,
    BrokerLoginStart,
    BrokerStatusResponse,
)
from app.services.broker_session_service import (
    consume_oauth_login_state,
    create_oauth_login_state,
    persist_broker_session,
)

logger = logging.getLogger(__name__)
router = APIRouter(
    prefix="/brokers",
    tags=["brokers"],
    dependencies=[Depends(require_admin)],
)

DbSession = Annotated[AsyncSession, Depends(get_db)]
BrokerCode = Literal["zerodha"]


def _validate_broker(broker: str) -> BrokerCode:
    normalized = broker.lower()
    if normalized != "zerodha":
        raise HTTPException(status_code=404, detail="Only Zerodha is supported")
    return "zerodha"


def _zerodha_client() -> ZerodhaAuthClient:
    settings = get_settings()
    if (
        not settings.zerodha_api_key
        or not settings.zerodha_api_secret
        or not settings.zerodha_api_secret.get_secret_value()
    ):
        raise HTTPException(status_code=503, detail="Zerodha credentials are not configured")
    return ZerodhaAuthClient(settings.zerodha_api_key, settings.zerodha_api_secret)


@router.post("/{broker}/login", response_model=BrokerLoginStart)
async def start_broker_login(broker: str, db: DbSession) -> BrokerLoginStart:
    provider = _validate_broker(broker)
    client = _zerodha_client()
    state = generate_oauth_state()
    await create_oauth_login_state(db, provider, state, ttl_seconds=600)
    return BrokerLoginStart(
        authorization_url=client.build_login_url(state),
        state=state,
        expires_in=600,
    )


@router.post("/{broker}/callback", response_model=BrokerCallbackResult)
async def complete_broker_login(
    broker: str,
    payload: BrokerCallbackRequest,
    db: DbSession,
) -> BrokerCallbackResult:
    provider = _validate_broker(broker)
    valid_state = await consume_oauth_login_state(db, provider, payload.state)
    if not valid_state:
        raise HTTPException(
            status_code=400,
            detail="OAuth state is invalid, expired, or already used",
        )

    try:
        grant = await _zerodha_client().exchange_request_token(payload.request_token)
        await persist_broker_session(db, grant)
    except HTTPException:
        raise
    except BrokerConfigurationError as exc:
        raise HTTPException(status_code=503, detail="Zerodha credentials are incomplete") from exc
    except BrokerAuthenticationError as exc:
        logger.warning("Zerodha authentication exchange failed")
        raise HTTPException(status_code=502, detail="Zerodha authentication was rejected") from exc
    except Exception as exc:
        logger.exception("Zerodha broker session persistence failed")
        raise HTTPException(status_code=503, detail="Zerodha session could not be saved") from exc

    return BrokerCallbackResult(
        broker=grant.broker.value,
        connected=True,
        broker_user_id=grant.broker_user_id,
        account_id=grant.account_id,
        expires_at=grant.expires_at.isoformat(),
    )


@router.get("/status", response_model=BrokerStatusResponse)
async def broker_status(db: DbSession) -> BrokerStatusResponse:
    settings = get_settings()
    now = datetime.now(UTC)
    result = await db.execute(
        select(BrokerSession)
        .where(
            BrokerSession.broker == "ZERODHA",
            BrokerSession.status == "ACTIVE",
        )
        .order_by(BrokerSession.created_at.desc())
    )
    session = result.scalars().first()
    configured = bool(
        settings.zerodha_api_key
        and settings.zerodha_api_secret
        and settings.zerodha_api_secret.get_secret_value()
    )
    if not configured:
        state = "NOT_CONFIGURED"
    elif session is None:
        state = "NOT_CONNECTED"
    elif session.expires_at <= now:
        session.status = "EXPIRED"
        state = "EXPIRED"
    else:
        state = "ACTIVE"

    if session is not None and session.status == "EXPIRED":
        await db.commit()

    return BrokerStatusResponse(
        execution_broker=settings.default_execution_broker,
        trading_mode=settings.trading_mode,
        live_trading_enabled=settings.live_trading_enabled,
        brokers=[
            BrokerConnectionStatus(
                broker="ZERODHA",
                configured=configured,
                connected=state == "ACTIVE",
                session_status=state,
                account_id=session.account_id if session and state == "ACTIVE" else None,
                broker_user_id=(
                    session.broker_user_id if session and state == "ACTIVE" else None
                ),
                expires_at=(
                    session.expires_at.isoformat()
                    if session and state == "ACTIVE"
                    else None
                ),
                selected_for_execution=False,
            )
        ],
    )
