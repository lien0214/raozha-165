"""LLM 供應者：全系統共用的限速（S-12）與 Bedrock（用假的 boto3，不打真的 API）。"""

import asyncio
import sys
import types

import pytest

from raozha_agent.agent import AgentSettings, make_provider
from raozha_agent.providers import Bedrock, LLMError, RateLimited, Scripted


def test_requests_are_spaced_by_min_interval():
    inner = Scripted(fn=lambda s, u: "{}")
    p = RateLimited(inner, min_interval_s=0.05, max_wait_s=5)

    async def run():
        await asyncio.gather(*(p.complete("s", f"u{i}") for i in range(4)))

    asyncio.run(run())
    gaps = [b - a for a, b in zip(p.sent, p.sent[1:], strict=False)]
    assert len(p.sent) == 4 and all(g >= 0.045 for g in gaps), gaps


def test_queue_too_long_gives_up_without_calling_provider():
    inner = Scripted(fn=lambda s, u: "{}")
    p = RateLimited(inner, min_interval_s=10, max_wait_s=1)

    async def run():
        await p.complete("s", "first")
        with pytest.raises(LLMError, match="queue too long"):
            await p.complete("s", "second")

    asyncio.run(run())
    assert len(inner.calls) == 1


def test_make_provider_always_rate_limits():
    p = make_provider(AgentSettings(provider="bedrock", model="m", min_interval_s=1.1))
    assert isinstance(p, RateLimited) and p.min_interval_s == 1.1 and isinstance(p.inner, Bedrock)
    assert p.inner.region == "us-west-2"
    assert make_provider(AgentSettings(provider="none")) is None


def test_bedrock_converse_and_client_reuse(monkeypatch):
    made, calls = [], []

    class FakeClient:
        def converse(self, **kw):
            calls.append(kw)
            return {
                "output": {"message": {"content": [{"text": '{"ok": true}'}]}},
                "usage": {"inputTokens": 12, "outputTokens": 3},
            }

    fake = types.ModuleType("boto3")
    fake.client = lambda name, region_name=None: made.append((name, region_name)) or FakeClient()
    monkeypatch.setitem(sys.modules, "boto3", fake)
    b = Bedrock("us.anthropic.test", "us-west-2")

    async def run():
        return [await b.complete("sys", "hi", max_tokens=50) for _ in range(2)]

    out = asyncio.run(run())
    assert out[0].text == '{"ok": true}' and out[0].input_tokens == 12
    assert made == [("bedrock-runtime", "us-west-2")]  # 只建一次 client
    assert calls[0]["modelId"] == "us.anthropic.test" and calls[0]["inferenceConfig"]["maxTokens"] == 50


def test_bedrock_claude_5_has_no_temperature(monkeypatch):
    calls = []

    class FakeClient:
        def converse(self, **kw):
            calls.append(kw)
            return {"output": {"message": {"content": [{"reasoningContent": {}}, {"text": "{}"}]}}, "usage": {}}

    fake = types.ModuleType("boto3")
    fake.client = lambda name, region_name=None: FakeClient()
    monkeypatch.setitem(sys.modules, "boto3", fake)
    for m in ("us.anthropic.claude-haiku-5-5", "us.anthropic.claude-haiku-4-5-20251001-v1:0"):
        assert asyncio.run(Bedrock(m).complete("s", "u")).text == "{}"
    assert "temperature" not in calls[0]["inferenceConfig"]
    assert calls[0]["additionalModelRequestFields"] == {"thinking": {"type": "disabled"}}
    assert calls[1]["inferenceConfig"]["temperature"] == 0 and "additionalModelRequestFields" not in calls[1]
