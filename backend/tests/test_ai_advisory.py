from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from app.ai import service
from app.ai.schemas import AIAdvisoryRequest, AIAdvisoryResult
from app.market_data.schemas import MarketTick
from app.strategies.schemas import StrategySignal


def _request() -> AIAdvisoryRequest:
    return AIAdvisoryRequest(
        signal=StrategySignal(
            strategy_id="OPEN_EQUALS_LOW_HIGH",
            underlying="NIFTY",
            side="BUY_CE",
            underlying_price=25000,
            trigger_price=25000,
            underlying_stop_price=24980,
            underlying_target_price=25040,
            reason="OPEN_EQUALS_LOW_BULLISH",
            created_at="2026-12-31T04:00:00Z",
        ),
        market_context=[
            MarketTick(
                symbol="NIFTY50",
                display_name="NIFTY 50 · DEMO",
                last_price=25000,
                open_price=24990,
                high_price=25010,
                low_price=24980,
                previous_close=24950,
                change=50,
                change_percent=0.2,
                volume=100000,
                timestamp="2026-12-31T04:00:00Z",
                source="SIMULATED",
            )
        ],
    )


def test_ai_advisory_schema_rejects_non_advisory_authority():
    with pytest.raises(ValueError):
        AIAdvisoryResult(
            verdict="SUPPORTS",
            confidence=0.8,
            rationale=["The supplied tick supports the existing signal."],
            advisory_only=False,
        )


@pytest.mark.asyncio
async def test_ai_advisory_uses_structured_output_and_returns_only_advice(monkeypatch):
    expected = AIAdvisoryResult(
        verdict="CAUTION",
        confidence=0.4,
        rationale=["The only supplied market tick is simulated."],
        risk_flags=["SIMULATED_DATA"],
    )

    class FakeResponses:
        async def parse(self, **kwargs):
            assert kwargs["text_format"] is AIAdvisoryResult
            assert "Do not create" in kwargs["input"][0]["content"]
            return SimpleNamespace(output_parsed=expected)

    class FakeClient:
        def __init__(self, **kwargs):
            self.responses = FakeResponses()
            self.closed = False

        async def close(self):
            self.closed = True

    monkeypatch.setattr(service, "AsyncOpenAI", FakeClient)
    monkeypatch.setattr(
        service,
        "get_settings",
        lambda: SimpleNamespace(
            openai_api_key=SecretStr("test-key"),
            openai_model="test-model",
        ),
    )

    result, model = await service.generate_advisory(_request())
    assert result.verdict == "CAUTION"
    assert result.advisory_only is True
    assert result.risk_flags == ["SIMULATED_DATA"]
    assert model == "test-model"


@pytest.mark.asyncio
async def test_ai_advisory_requires_key_and_model(monkeypatch):
    monkeypatch.setattr(
        service,
        "get_settings",
        lambda: SimpleNamespace(openai_api_key=None, openai_model=None),
    )
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        await service.generate_advisory(_request())
