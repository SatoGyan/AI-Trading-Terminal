from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.system_setting import SystemSetting

ALLOWED_SETTING_KEYS = {"dashboard_preferences", "market_watchlist", "ui_preferences"}


async def read_settings(session: AsyncSession) -> dict[str, dict]:
    result = await session.execute(select(SystemSetting))
    return {row.key: row.value for row in result.scalars().all()}


async def write_setting(session: AsyncSession, key: str, value: dict) -> dict:
    if key not in ALLOWED_SETTING_KEYS:
        raise ValueError(f"Setting key is not editable in Phase 1: {key}")
    row = await session.get(SystemSetting, key)
    if row is None:
        row = SystemSetting(key=key, value=value)
        session.add(row)
    else:
        row.value = value
    await session.commit()
    await session.refresh(row)
    return {"key": row.key, "value": row.value}
