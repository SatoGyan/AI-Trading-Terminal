from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import UUID

from pydantic import SecretStr
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.brokers.base import BrokerSessionGrant
from app.core.config import get_settings
from app.core.token_vault import TokenVault
from app.db.models.broker_session import BrokerSession
from app.db.models.oauth_login_state import OAuthLoginState


def _token_vault() -> TokenVault:
    key = get_settings().broker_token_encryption_key
    if key is None or not key.get_secret_value():
        raise RuntimeError("BROKER_TOKEN_ENCRYPTION_KEY is not configured")
    return TokenVault(key)


def digest_oauth_state(state: str) -> str:
    if not state:
        raise ValueError("OAuth state cannot be empty")
    return sha256(state.encode("utf-8")).hexdigest()


def _validate_broker(broker: str) -> str:
    if broker.strip().upper() != "ZERODHA":
        raise ValueError("Only Zerodha broker sessions are supported")
    return "ZERODHA"


async def create_oauth_login_state(
    db: AsyncSession,
    broker: str,
    raw_state: str,
    ttl_seconds: int = 600,
) -> UUID:
    broker_name = _validate_broker(broker)
    if ttl_seconds < 60 or ttl_seconds > 900:
        raise ValueError("OAuth state TTL must be between 60 and 900 seconds")
    row = OAuthLoginState(
        broker=broker_name,
        state_digest=digest_oauth_state(raw_state),
        expires_at=datetime.now(UTC) + timedelta(seconds=ttl_seconds),
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row.id


async def consume_oauth_login_state(
    db: AsyncSession,
    broker: str,
    raw_state: str | None,
    now: datetime | None = None,
) -> bool:
    if not raw_state:
        return False
    try:
        broker_name = _validate_broker(broker)
    except ValueError:
        return False
    moment = now or datetime.now(UTC)
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    statement = (
        select(OAuthLoginState)
        .where(
            OAuthLoginState.broker == broker_name,
            OAuthLoginState.state_digest == digest_oauth_state(raw_state),
        )
        .with_for_update()
    )
    result = await db.execute(statement)
    row = result.scalar_one_or_none()
    if row is None or row.consumed_at is not None or row.expires_at <= moment:
        await db.rollback()
        return False
    row.consumed_at = moment
    await db.commit()
    return True


async def persist_broker_session(
    db: AsyncSession,
    grant: BrokerSessionGrant,
    vault: TokenVault | None = None,
) -> UUID:
    if grant.broker.value != "ZERODHA":
        raise ValueError("Only Zerodha broker sessions are supported")
    token_vault = vault or _token_vault()
    await db.execute(
        update(BrokerSession)
        .where(
            BrokerSession.broker == grant.broker.value,
            BrokerSession.broker_user_id == grant.broker_user_id,
            BrokerSession.status == "ACTIVE",
        )
        .values(status="REVOKED")
    )
    row = BrokerSession(
        broker=grant.broker.value,
        broker_user_id=grant.broker_user_id,
        account_id=grant.account_id,
        encrypted_access_token=token_vault.encrypt(grant.access_token),
        expires_at=grant.expires_at,
        status="ACTIVE",
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row.id


async def load_active_broker_token(
    db: AsyncSession,
    broker: str,
    broker_user_id: str,
    vault: TokenVault | None = None,
    now: datetime | None = None,
) -> SecretStr | None:
    try:
        broker_name = _validate_broker(broker)
    except ValueError:
        return None
    moment = now or datetime.now(UTC)
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    statement = (
        select(BrokerSession)
        .where(
            BrokerSession.broker == broker_name,
            BrokerSession.broker_user_id == broker_user_id,
            BrokerSession.status == "ACTIVE",
        )
        .order_by(BrokerSession.created_at.desc())
        .limit(1)
        .with_for_update()
    )
    result = await db.execute(statement)
    row = result.scalar_one_or_none()
    if row is None:
        await db.rollback()
        return None
    if row.expires_at <= moment:
        row.status = "EXPIRED"
        await db.commit()
        return None
    token_vault = vault or _token_vault()
    token = token_vault.decrypt(row.encrypted_access_token)
    await db.commit()
    return token


async def delete_expired_oauth_states(
    db: AsyncSession, now: datetime | None = None
) -> int:
    moment = now or datetime.now(UTC)
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    result = await db.execute(
        delete(OAuthLoginState).where(
            (OAuthLoginState.expires_at <= moment)
            | (OAuthLoginState.consumed_at.is_not(None))
        )
    )
    await db.commit()
    return int(result.rowcount or 0)
