"""LLM 版的理解：每句定稿呼叫一次，輸出結構化 JSON，驗證過才算數。

防線（harness 綜述：正確性要在 runtime 強制，不能只靠 prompt）：
1. 輸出格式：JSON schema（支援的提供者會用 guided decoding，代碼只能從清單選）
2. 白名單：特徵代碼、用途、稱謂、決定、行員動作都只能用 catalog 裡的值
3. 證據：每個特徵的 quote 必須真的出現在「這一句」裡（textmatch.contains），不然丟掉
4. 角色：特徵只能來自客戶說的話；行員動作只能來自行員說的話
5. 任何一步失敗 → 回傳 None，由呼叫端退回規則引擎
"""

from __future__ import annotations

import json
import re

from raozha_common import textmatch
from raozha_common.catalog import DECISIONS, PURPOSES, RELATIONS, TELLER_ACTIONS, Catalog
from raozha_common.observation import Finding, Observation, Purpose, TurnContext, allowed
from raozha_common.sop import SOP

from .providers import LLMError, Provider

PROMPT_VERSION = "extract-v1"

SCHEMA: dict = {
    "type": "object",
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"code": {"type": "string", "enum": allowed()["codes"]}, "quote": {"type": "string"}},
                "required": ["code", "quote"],
            },
        },
        "purpose": {
            "anyOf": [
                {"type": "null"},
                {
                    "type": "object",
                    "properties": {"key": {"type": "string", "enum": list(PURPOSES)}, "quote": {"type": "string"}},
                    "required": ["key", "quote"],
                },
            ]
        },
        "relation": {"anyOf": [{"type": "null"}, {"type": "string", "enum": RELATIONS}]},
        "denial": {"type": "boolean"},
        "wants_165": {"type": "boolean"},
        "decision": {"anyOf": [{"type": "null"}, {"type": "string", "enum": list(DECISIONS)}]},
        "teller_did": {"type": "array", "items": {"type": "string", "enum": list(TELLER_ACTIONS)}},
    },
    "required": ["findings", "purpose", "relation", "denial", "wants_165", "decision", "teller_did"],
}


def system_prompt(sop: SOP) -> str:
    purposes = "、".join(f"{k}（{v}）" for k, v in PURPOSES.items())
    actions = "、".join(f"{k}（{v}）" for k, v in TELLER_ACTIONS.items())
    return f"""你是銀行臨櫃「關懷提問」系統裡的對話理解模組。行員正在跟一位要匯款或領現的客戶（多半是長輩）對話。
你只負責判斷【新的一句】說了什麼，輸出 JSON。不要下結論、不要給建議、不要判斷是不是詐騙。

## 話術特徵（findings）——只從「客戶」說的話裡找
{Catalog().conversation_definitions()}

## 規則
1. 只根據【新的一句】標註；【前面的對話】只用來理解「他」「對方」指誰。前面已經說過的特徵不用再標。
2. quote 必須是從【新的一句】逐字複製的連續片段（4–30 字），不可改寫、摘要或補字。
3. 否定、反駁、轉述別人的提醒都不算。例如「我知道警察不會叫人匯錢」不算 AUTHORITY_CLAIM；「我沒有要投資」不算 HIGH_RETURN。
4. 拿不準就不要標。寧可漏標，不要亂標。
5. 逐字稿來自語音辨識，可能有錯字（台語常被轉成國語的近音字，例如「監管」可能變成「監控」「堅管」）。請依上下文理解意思，但 quote 仍照原文複製。
6. COVER_STORY 只在新的一句說的用途或收款人，跟【已知用途】明顯不同時才標。
7. 新的一句是「行員」說的：findings、purpose、relation、denial、wants_165、decision 都留空，只填 teller_did。

## 其他欄位
- purpose：客戶說這筆錢的用途，key 從這些選：{purposes}。沒說就 null。
- relation：客戶說錢要給誰／收款人是誰，跟客戶的關係（{"、".join(RELATIONS)}）。沒說就 null。
- denial：客戶轉述家人說不認識收款人、沒有要錢、沒有換號碼。
- wants_165：客戶說不會打 165、手機不太會用。
- decision：只有客戶明確表達時才填：withdraw（今天不辦了）、hold（先回家跟家人討論）、insist（還是要辦）。
- teller_did：只有行員說的話才填，行員做到了哪些動作：{actions}。

只輸出一個 JSON 物件，欄位：findings、purpose、relation、denial、wants_165、decision、teller_did。
（SOP：{sop.ref}；提示版本：{PROMPT_VERSION}）"""


def user_prompt(ctx: TurnContext) -> str:
    who = {"T": "行員", "C": "客戶"}
    recent = "\n".join(f"{who[t.sp]}：{t.text}" for t in ctx.recent[-6:]) or "（沒有）"
    labels = "、".join(ctx.known_patterns) or "（沒有）"
    return (
        f"【交易】{ctx.txn or '（未提供）'}\n"
        f"【已知特徵】{labels}\n"
        f"【已知用途】{'、'.join(ctx.purposes) or '（沒有）'}\n"
        f"【前面的對話】\n{recent}\n"
        f"【新的一句】{who[ctx.turn.sp]}：{ctx.turn.text}"
    )


def parse_json(text: str) -> dict:
    t = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    m = re.search(r"\{.*\}", t, flags=re.S)
    if not m:
        raise ValueError("no JSON object")
    return json.loads(m.group(0))


def verify(ctx: TurnContext, data: dict) -> Observation:
    """把 LLM 的 JSON 變成 Observation；不合規的項目丟掉並記錄在 dropped。"""
    t = ctx.turn
    ok_codes = set(allowed()["codes"])
    obs = Observation(turn_id=t.turn_id, by="llm")
    dropped: list[str] = []
    customer = t.sp == "C"
    seen: set[str] = set()
    for f in data.get("findings") or []:
        code, quote = str(f.get("code", "")), str(f.get("quote", ""))
        if not customer:
            dropped.append(f"{code}: not a customer turn")
        elif code not in ok_codes:
            dropped.append(f"{code}: unknown code")
        elif not textmatch.contains(t.text, quote):
            dropped.append(f"{code}: quote not in turn ({quote[:20]})")
        elif code not in seen:
            seen.add(code)
            obs.findings.append(Finding(code=code, quote=quote))
    p = data.get("purpose")
    if customer and isinstance(p, dict):
        if p.get("key") in PURPOSES:
            obs.purpose = Purpose(key=p["key"], label=PURPOSES[p["key"]], quote=str(p.get("quote", "")))
        else:
            dropped.append(f"purpose: {p.get('key')}")
    rel = data.get("relation")
    if customer and rel:
        if rel in RELATIONS and textmatch.contains(t.text, rel, min_len=1):
            obs.relation = rel
        else:
            dropped.append(f"relation: {rel}")
    if customer:
        obs.denial = bool(data.get("denial"))
        obs.wants_165 = bool(data.get("wants_165"))
        d = data.get("decision")
        if d in DECISIONS:
            obs.decision = d
        elif d:
            dropped.append(f"decision: {d}")
    else:
        obs.teller_did = [a for a in data.get("teller_did") or [] if a in TELLER_ACTIONS]
    obs.dropped = dropped
    return obs


class LLMAnalyzer:
    name = "llm"

    def __init__(self, provider: Provider, sop: SOP, use_schema: bool = True, max_tokens: int = 500):
        self.provider = provider
        self.sop = sop
        self.use_schema = use_schema
        self.max_tokens = max_tokens
        self._system = system_prompt(sop)

    async def analyze(self, ctx: TurnContext) -> Observation:
        """失敗會 raise（LLMError／ValueError），由 Agent 決定怎麼退回。"""
        c = await self.provider.complete(
            self._system, user_prompt(ctx), max_tokens=self.max_tokens, json_schema=SCHEMA if self.use_schema else None
        )
        try:
            data = parse_json(c.text)
        except (ValueError, json.JSONDecodeError) as e:
            raise LLMError(f"bad JSON from {c.model}: {c.text[:120]}") from e
        obs = verify(ctx, data)
        obs.model, obs.latency_ms = c.model, c.latency_ms
        return obs
