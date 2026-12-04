"""提問改寫：把 SOP 這一步的標準問法，改寫成符合眼前這段對話的一句話（給行員參考，行員自己決定要不要用）。

驗證（不合格就不顯示，行員仍看得到 SOP 的標準問法）：
- 不能有禁用語（詐騙、被騙…）、不能要求密碼／驗證碼／提款卡
- 8–36 字、要是問句
"""

from __future__ import annotations

import json
import re

from raozha_common import textmatch
from raozha_common.observation import TurnContext
from raozha_common.sop import SOP

from .llm import parse_json
from .providers import Provider

PROMPT_VERSION = "phrase-v1"
FORBIDDEN = re.compile(r"密碼|驗證碼|提款卡|身分證字號|網銀帳號")
SCHEMA = {"type": "object", "properties": {"ask": {"type": "string"}}, "required": ["ask"]}


def system_prompt(sop: SOP) -> str:
    return (
        "你是銀行臨櫃的資深行員教練。行員正在關懷一位要匯款的長輩，請幫行員想「下一句可以怎麼問」。\n"
        f"原則：{sop.style}\n"
        "用客戶剛剛說的內容接著問，讓客戶自己說出細節或發現矛盾；不要下結論、不要說教、不要提到「詐騙」。\n"
        '只輸出 JSON：{"ask": "一句問句"}'
    )


def user_prompt(ctx: TurnContext, goal: str, standard: list[str]) -> str:
    who = {"T": "行員", "C": "客戶"}
    recent = "\n".join(f"{who[t.sp]}：{t.text}" for t in [*ctx.recent[-5:], ctx.turn])
    return (
        f"【交易】{ctx.txn}\n【已知特徵】{'、'.join(ctx.known_patterns) or '（沒有）'}\n"
        f"【這一步要確認】{goal}\n【標準問法】{'；'.join(standard)}\n【最近的對話】\n{recent}"
        + (f"\n【客戶最後一句的聲音】聽起來{ctx.voice}：語氣放慢、先安撫" if ctx.voice else "")
    )


def valid(ask: str, banned: list[str]) -> bool:
    a = ask.strip()
    return (
        8 <= len(a) <= 36
        and textmatch.find_banned(a, banned) is None
        and not FORBIDDEN.search(a)
        and (a.endswith(("？", "?")) or a.endswith(("嗎", "呢")))
    )


class Phraser:
    def __init__(self, provider: Provider, sop: SOP):
        self.provider, self.sop = provider, sop
        self._system = system_prompt(sop)

    async def suggest(self, ctx: TurnContext, goal_key: str, standard: list[str]) -> str | None:
        g = self.sop.goal(goal_key)
        if g is None:
            return None
        c = await self.provider.complete(
            self._system, user_prompt(ctx, g.description, standard or [g.ask]), max_tokens=120, json_schema=SCHEMA
        )
        try:
            data = parse_json(c.text)
            ask = str(data.get("ask") or "").strip() if isinstance(data, dict) else ""
        except (ValueError, json.JSONDecodeError):
            return None
        return ask if valid(ask, self.sop.banned) else None
