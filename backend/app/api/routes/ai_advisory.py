import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.ai.schemas import AIAdvisoryRequest, AIAdvisoryResponse
from app.ai.service import generate_advisory
from app.api.routes.settings import require_admin

logger = logging.getLogger(__name__)
router = APIRouter(
    prefix="/ai",
    tags=["ai-advisory"],
    dependencies=[Depends(require_admin)],
)


@router.post("/advisory", response_model=AIAdvisoryResponse)
async def create_ai_advisory(payload: AIAdvisoryRequest) -> AIAdvisoryResponse:
    try:
        result, model = await generate_advisory(payload)
    except RuntimeError as exc:
        message = str(exc)
        if "not configured" in message:
            raise HTTPException(status_code=503, detail=message) from exc
        logger.warning("AI advisory returned no structured result")
        raise HTTPException(
            status_code=502,
            detail="AI advisory did not return a valid structured response",
        ) from exc
    except Exception as exc:
        logger.exception("AI advisory request failed")
        raise HTTPException(
            status_code=502,
            detail="AI advisory provider is unavailable",
        ) from exc
    return AIAdvisoryResponse(**result.model_dump(), model=model)
