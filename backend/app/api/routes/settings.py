import hmac
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import get_db
from app.schemas.settings import SettingUpdate
from app.services.settings_service import read_settings, write_setting

router = APIRouter(prefix="/settings", tags=["settings"])


def require_admin(x_admin_token: str | None = Header(default=None)) -> None:
    expected = get_settings().admin_api_token
    if expected is None or not expected.get_secret_value():
        raise HTTPException(status_code=503, detail="Admin settings API is not configured")
    if x_admin_token is None or not hmac.compare_digest(
        x_admin_token, expected.get_secret_value()
    ):
        raise HTTPException(status_code=401, detail="Invalid admin token")


@router.get("")
async def get_application_settings(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    return {"settings": await read_settings(db)}


@router.put("/{key}", dependencies=[Depends(require_admin)])
async def put_application_setting(
    key: str,
    payload: SettingUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    try:
        setting = await write_setting(db, key, payload.value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return setting
