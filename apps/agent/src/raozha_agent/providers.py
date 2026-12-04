"""LLM 提供者：同一個介面，換設定就能切換。

- openai：任何 OpenAI 相容的 /v1/chat/completions（開發期用 ryan5080 上的 vLLM，免費）
- anthropic：Claude（Messages API）
- bedrock：AWS Bedrock Converse API（需要 boto3，`uv sync --extra bedrock`）
- scripted：寫死的回覆，測試用

只做一件事：送 system + user，拿回文字。JSON 的解析與驗證在 llm.py。
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from dataclasses import dataclass, field
from typing import Protocol

import httpx


class LLMError(Exception):
    pass


@dataclass
class Completion:
    text: str
    model: str
    latency_ms: int
    input_tokens: int | None = None
    output_tokens: int | None = None


class Provider(Protocol):
    name: str

    async def complete(
        self, system: str, user: str, *, max_tokens: int = 600, json_schema: dict | None = None
    ) -> Completion: ...


@dataclass
class OpenAICompatible:
    base_url: str
    model: str
    api_key: str = ""
    timeout_s: float = 20.0
    # 例如 Qwen3 關閉思考：{"chat_template_kwargs": {"enable_thinking": False}}
    extra_body: dict = field(default_factory=dict)
    temperature: float = 0.0
    name: str = "openai"

    async def complete(
        self, system: str, user: str, *, max_tokens: int = 600, json_schema: dict | None = None
    ) -> Completion:
        body: dict = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "max_tokens": max_tokens,
            "temperature": self.temperature,
            **self.extra_body,
        }
        if json_schema:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "observation", "schema": json_schema},
            }
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=self.timeout_s) as c:
                r = await c.post(f"{self.base_url.rstrip('/')}/chat/completions", json=body, headers=headers)
                r.raise_for_status()
        except httpx.HTTPError as e:
            raise LLMError(f"{self.name}: {e}") from e
        d = r.json()
        u = d.get("usage") or {}
        return Completion(
            text=d["choices"][0]["message"]["content"] or "",
            model=d.get("model", self.model),
            latency_ms=int((time.perf_counter() - t0) * 1000),
            input_tokens=u.get("prompt_tokens"),
            output_tokens=u.get("completion_tokens"),
        )


@dataclass
class Anthropic:
    api_key: str
    model: str = "claude-sonnet-5-5"
    timeout_s: float = 20.0
    name: str = "anthropic"

    async def complete(
        self, system: str, user: str, *, max_tokens: int = 600, json_schema: dict | None = None
    ) -> Completion:
        body = {
            "model": self.model,
            "max_tokens": max_tokens,
            "temperature": 0,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }
        headers = {"x-api-key": self.api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=self.timeout_s) as c:
                r = await c.post("https://api.anthropic.com/v1/messages", json=body, headers=headers)
                r.raise_for_status()
        except httpx.HTTPError as e:
            raise LLMError(f"{self.name}: {e}") from e
        d = r.json()
        text = "".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text")
        u = d.get("usage") or {}
        return Completion(
            text,
            d.get("model", self.model),
            int((time.perf_counter() - t0) * 1000),
            u.get("input_tokens"),
            u.get("output_tokens"),
        )


_NO_TEMPERATURE = re.compile(
    r"claude-(haiku|sonnet|opus|fable)-5"
)  # 這一代不收 temperature（送了就 ValidationException）
_THINKS = re.compile(r"claude-haiku-5-5")  # 預設會先思考；實測（2026-12-04）關掉後單句 4–5 秒 → 1–2 秒


@dataclass
class Bedrock:
    model_id: str
    region: str = "us-west-2"
    name: str = "bedrock"
    _client: object = field(default=None, repr=False)

    async def complete(
        self, system: str, user: str, *, max_tokens: int = 600, json_schema: dict | None = None
    ) -> Completion:
        try:
            import boto3  # noqa: PLC0415 — 選用依賴
        except ImportError as e:
            raise LLMError("bedrock needs boto3 (uv sync --extra bedrock)") from e
        if self._client is None:  # 重複使用（每次建 client 要多花幾十到幾百毫秒）
            self._client = boto3.client("bedrock-runtime", region_name=self.region)
        client = self._client
        t0 = time.perf_counter()

        cfg: dict = {"maxTokens": max_tokens}
        if not _NO_TEMPERATURE.search(self.model_id):
            cfg["temperature"] = 0
        extra = (
            {"additionalModelRequestFields": {"thinking": {"type": "disabled"}}}
            if _THINKS.search(self.model_id)
            else {}
        )

        def call():
            return client.converse(
                modelId=self.model_id,
                system=[{"text": system}],
                messages=[{"role": "user", "content": [{"text": user}]}],
                inferenceConfig=cfg,
                **extra,
            )

        try:
            d = await asyncio.to_thread(call)
        except Exception as e:  # noqa: BLE001
            raise LLMError(f"{self.name}: {e}") from e
        text = "".join(b.get("text", "") for b in d["output"]["message"]["content"])
        u = d.get("usage") or {}
        return Completion(
            text, self.model_id, int((time.perf_counter() - t0) * 1000), u.get("inputTokens"), u.get("outputTokens")
        )


class RateLimited:
    """全系統共用的限速：送出到供應者的請求，間隔至少 min_interval_s（黑客松規範：Bedrock 每秒少於 1 個）。

    排隊超過 max_wait_s 就直接放棄（raise LLMError）：理解退回規則、改寫提問不顯示，服務不會卡住。
    理解與改寫共用同一個 provider 物件，所以共用同一個限速器。
    """

    def __init__(self, inner: Provider, min_interval_s: float = 1.1, max_wait_s: float = 8.0, clock=None):
        self.inner = inner
        self.name = inner.name
        self.min_interval_s = min_interval_s
        self.max_wait_s = max_wait_s
        self._clock = clock or time.monotonic
        self._next = 0.0  # 下一個可以送出的時間
        self.sent: list[float] = []  # 送出時間（測試與監看用，只留最近 50 筆）

    async def complete(
        self, system: str, user: str, *, max_tokens: int = 600, json_schema: dict | None = None
    ) -> Completion:
        now = self._clock()
        slot = max(now, self._next)
        wait = slot - now
        if wait > self.max_wait_s:
            raise LLMError(f"{self.name}: rate limit queue too long ({wait:.1f}s)")
        self._next = slot + self.min_interval_s  # 先佔位（單一 event loop，不需要鎖）
        if wait > 0:
            await asyncio.sleep(wait)
        self.sent = [*self.sent[-49:], self._clock()]
        return await self.inner.complete(system, user, max_tokens=max_tokens, json_schema=json_schema)


@dataclass
class Scripted:
    """測試用：依序回傳寫好的回覆（或用函式依輸入產生）。"""

    replies: list[str] | None = None
    fn: object = None  # Callable[[str, str], str]
    delay_s: float = 0.0
    name: str = "scripted"
    calls: list[tuple[str, str]] = field(default_factory=list)

    async def complete(
        self, system: str, user: str, *, max_tokens: int = 600, json_schema: dict | None = None
    ) -> Completion:
        self.calls.append((system, user))
        if self.delay_s:
            await asyncio.sleep(self.delay_s)
        if self.fn is not None:
            text = self.fn(system, user)  # type: ignore[operator]
        elif self.replies:
            text = self.replies.pop(0)
        else:
            raise LLMError("scripted: no more replies")
        if isinstance(text, Exception):
            raise text
        return Completion(
            text=text if isinstance(text, str) else json.dumps(text, ensure_ascii=False), model="scripted", latency_ms=0
        )
