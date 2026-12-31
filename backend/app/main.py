from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import dispose_engine
from app.market_data.engine import market_data_engine
from app.market_data.manager import market_feed_manager
from app.strategies.automation import strategy_automation_manager

settings = get_settings()
configure_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await market_feed_manager.start()
    await market_data_engine.start()
    await strategy_automation_manager.start()
    try:
        yield
    finally:
        await strategy_automation_manager.shutdown()
        await market_feed_manager.shutdown()
        await market_data_engine.stop()
        await dispose_engine()


app = FastAPI(title=settings.app_name, version="0.3.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "PUT", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID", "X-Admin-Token"],
)
app.include_router(api_router)
