from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
import pytest_asyncio
from cryptography.fernet import Fernet
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.brokers.base import BrokerName, BrokerSessionGrant
from app.brokers.oauth_state import generate_oauth_state
from app.core.config import get_settings
from app.core.token_vault import TokenVault
from app.db.models.broker_session import BrokerSession
from app.db.models.oauth_login_state import OAuthLoginState
from app.services.broker_session_service import (
    consume_oauth_login_state,
    create_oauth_login_state,
    load_active_broker_token,
    persist_broker_session,
)


@pytest_asyncio.fixture
async def db_session():
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as session:
            yield session
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_zerodha_oauth_state_is_one_time(db_session):
    state = generate_oauth_state()
    state_id = await create_oauth_login_state(db_session, "ZERODHA", state)
    assert await consume_oauth_login_state(db_session, "ZERODHA", state)
    assert not await consume_oauth_login_state(db_session, "ZERODHA", state)
    row = await db_session.get(OAuthLoginState, state_id)
    if row is not None:
        await db_session.delete(row)
        await db_session.commit()


@pytest.mark.asyncio
async def test_unsupported_broker_oauth_state_is_rejected(db_session):
    with pytest.raises(ValueError, match="Only Zerodha"):
        await create_oauth_login_state(db_session, "SHOONYA", generate_oauth_state())


@pytest.mark.asyncio
async def test_expired_oauth_state_cannot_be_consumed(db_session):
    state = generate_oauth_state()
    state_id = await create_oauth_login_state(db_session, "ZERODHA", state)
    future = datetime.now(UTC) + timedelta(minutes=20)
    assert not await consume_oauth_login_state(db_session, "ZERODHA", state, now=future)
    row = await db_session.get(OAuthLoginState, state_id)
    if row is not None:
        await db_session.delete(row)
        await db_session.commit()


@pytest.mark.asyncio
async def test_broker_session_token_is_encrypted_and_expires(db_session):
    user_id = f"TEST-{uuid4()}"
    vault = TokenVault(Fernet.generate_key().decode())
    grant = BrokerSessionGrant(
        broker=BrokerName.ZERODHA,
        broker_user_id=user_id,
        account_id=f"ACT-{user_id}",
        access_token=SecretStr("test-access-token"),
        expires_at=datetime.now(UTC) + timedelta(minutes=5),
    )
    session_id = await persist_broker_session(db_session, grant, vault=vault)
    row = await db_session.get(BrokerSession, session_id)
    assert row is not None
    assert row.encrypted_access_token != "test-access-token"

    loaded = await load_active_broker_token(db_session, "ZERODHA", user_id, vault=vault)
    assert loaded is not None
    assert loaded.get_secret_value() == "test-access-token"

    expired = await load_active_broker_token(
        db_session,
        "ZERODHA",
        user_id,
        vault=vault,
        now=datetime.now(UTC) + timedelta(minutes=10),
    )
    assert expired is None
    await db_session.delete(row)
    await db_session.commit()
