import logging
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.settings import require_admin
from app.brokers.errors import BrokerAuthenticationError, BrokerConfigurationError
from app.brokers.oauth_state import generate_oauth_state
from app.brokers.shoonya.auth import ShoonyaAuthClient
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
BrokerCode = Literal["shoonya", "zerodha"]


def _validate_broker(broker: str) -> BrokerCode:
    normalized = broker.lower()
    if normalized not in {"shoonya", "zerodha"}:
        raise HTTPException(status_code=404, detail="Unsupported broker")
    return normalized  # type: ignore[return-value]


def _shoonya_client() -> ShoonyaAuthClient:
    settings = get_settings()
    if not all(
        [
            settings.shoonya_client_id,
            settings.shoonya_user_id,
            settings.shoonya_secret_code,
            settings.shoonya_secret_code.get_secret_value()
            if settings.shoonya_secret_code
            else None,
        ]
    ):
        raise HTTPException(status_code=503, detail="Shoonya credentials are not configured")
    return ShoonyaAuthClient(
        settings.shoonya_client_id or "",
        settings.shoonya_user_id or "",
        settings.shoonya_secret_code,
    )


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
    if provider == "shoonya":
        client = _shoonya_client()
    else:
        client = _zerodha_client()

    state = generate_oauth_state()
    await create_oauth_login_state(db, provider, state, ttl_seconds=600)

    if provider == "shoonya":
        # Shoonya's manual OAuth authorize URL documents client_id only.
        authorization_url = client.build_login_url()
    else:
        # Kite forwards redirect_params to the registered redirect URL.
        authorization_url = client.build_login_url(state)

    return BrokerLoginStart(
        authorization_url=authorization_url,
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
        if provider == "shoonya":
            if payload.code is None:
                raise HTTPException(status_code=400, detail="Shoonya callback code is required")
            grant = await _shoonya_client().exchange_auth_code(payload.code)
        else:
            if payload.request_token is None:
                raise HTTPException(
                    status_code=400, detail="Zerodha request_token is required"
                )
            grant = await _zerodha_client().exchange_request_token(payload.request_token)
        await persist_broker_session(db, grant)
    except HTTPException:
        raise
    except BrokerConfigurationError as exc:
        raise HTTPException(status_code=503, detail="Broker credentials are incomplete") from exc
    except BrokerAuthenticationError as exc:
        logger.warning("Broker authentication exchange failed: broker=%s", provider)
        raise HTTPException(status_code=502, detail="Broker authentication was rejected") from exc
    except Exception as exc:
        logger.exception("Broker session persistence failed: broker=%s", provider)
        raise HTTPException(status_code=503, detail="Broker session could not be saved") from exc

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
        .where(BrokerSession.status == "ACTIVE")
        .order_by(BrokerSession.created_at.desc())
    )
    sessions = result.scalars().all()
    latest: dict[str, BrokerSession] = {}
    for session in sessions:
        if session.broker not in latest:
            latest[session.broker] = session

    brokers: list[BrokerConnectionStatus] = []
    for name in ("SHOONYA", "ZERODHA"):
        configured = (
            bool(
                settings.shoonya_client_id
                and settings.shoonya_user_id
                and settings.shoonya_secret_code
                and settings.shoonya_secret_code.get_secret_value()
            )
            if name == "SHOONYA"
            else bool(
                settings.zerodha_api_key
                and settings.zerodha_api_secret
                and settings.zerodha_api_secret.get_secret_value()
            )
        )
        session = latest.get(name)
        if not configured:
            state = "NOT_CONFIGURED"
        elif session is None:
            state = "NOT_CONNECTED"
        elif session.expires_at <= now:
            session.status = "EXPIRED"
            state = "EXPIRED"
        else:
            state = "ACTIVE"
        brokers.append(
            BrokerConnectionStatus(
                broker=name,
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
                selected_for_execution=(
                    settings.default_execution_broker == name and state == "ACTIVE"
                ),
            )
        )
    if any(session.status == "EXPIRED" for session in sessions):
        await db.commit()
    return BrokerStatusResponse(
        execution_broker=settings.default_execution_broker,
        trading_mode=settings.trading_mode,
        live_trading_enabled=settings.live_trading_enabled,
        brokers=brokers,
    )
