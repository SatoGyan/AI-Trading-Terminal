import json

from openai import AsyncOpenAI

from app.ai.schemas import AIAdvisoryRequest, AIAdvisoryResult
from app.core.config import get_settings

SYSTEM_PROMPT = """You are a cautious market-data reviewer for a paper-trading research tool.
Your task is limited to reviewing an already-created deterministic strategy signal against
the supplied market context. Do not create, change, or recommend an entry, exit, stop, target,
quantity, lot size, capital allocation, order, or broker action. Do not infer missing market
facts or current prices. If timestamps are stale, context is incomplete, or fields conflict,
choose CAUTION or NO_OPINION and explain why. Identify data-quality, volatility, trend,
liquidity, and event-risk concerns only when supported by the supplied context. A positive
verdict is not an instruction to trade and never overrides deterministic risk controls.
Always return advisory_only=true. Keep rationale brief, specific, and evidence-based."""


async def generate_advisory(
    payload: AIAdvisoryRequest,
) -> tuple[AIAdvisoryResult, str]:
    settings = get_settings()
    if settings.openai_api_key is None or not settings.openai_api_key.get_secret_value():
        raise RuntimeError("OPENAI_API_KEY is not configured")
    if not settings.openai_model:
        raise RuntimeError("OPENAI_MODEL is not configured")

    client = AsyncOpenAI(api_key=settings.openai_api_key.get_secret_value())
    try:
        response = await client.responses.parse(
            model=settings.openai_model,
            input=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": json.dumps(
                        payload.model_dump(mode="json"),
                        separators=(",", ":"),
                    ),
                },
            ],
            text_format=AIAdvisoryResult,
        )
        result = response.output_parsed
        if result is None:
            raise RuntimeError("AI returned no structured advisory")
        return result, settings.openai_model
    finally:
        await client.close()
