from fastapi import APIRouter

from app.api.routes.ai_advisory import router as ai_advisory_router
from app.api.routes.brokers import router as brokers_router
from app.api.routes.health import router as health_router
from app.api.routes.instruments import router as instruments_router
from app.api.routes.market_data import router as market_data_router
from app.api.routes.paper_trading import router as paper_trading_router
from app.api.routes.settings import router as settings_router
from app.api.routes.strategy_automation import router as strategy_automation_router
from app.core.config import get_settings

api_router = APIRouter()
settings = get_settings()
api_router.include_router(health_router, prefix=settings.api_prefix)
api_router.include_router(settings_router, prefix=settings.api_prefix)
api_router.include_router(brokers_router, prefix=settings.api_prefix)
api_router.include_router(market_data_router, prefix=settings.api_prefix)
api_router.include_router(paper_trading_router, prefix=settings.api_prefix)
api_router.include_router(instruments_router, prefix=settings.api_prefix)
api_router.include_router(ai_advisory_router, prefix=settings.api_prefix)
api_router.include_router(strategy_automation_router, prefix=settings.api_prefix)
