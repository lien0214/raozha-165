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
from raozha_common.catalog import AFFECTS, DECISIONS, PURPOSES, RELATIONS, TELLER_ACTIONS, Catalog
from raozha_common.observation import Finding, Observation, Purpose, TurnContext, allowed
from raozha_common.sop import SOP

from .providers import LLMError, Provider

PROMPT_VERSION = "extract-v6"  # v6：加聲音情緒（參考）

# 執行期的決定性檢查（prompt 寫了但 LLM 仍會違反的，用程式擋；見 eval/agent/ITERATIONS.md 第 4 輪）
REQUIRES = {"PRE_WARNED": r"銀行|行員|櫃台|櫃檯|郵局|你們|行裡"}  # 定義要求跟銀行有關

# 不用 anyOf／null：受限解碼（guided decoding）遇到「null 或物件」時，模型幾乎都選 null（2026-11-29 實測用途 0%）。
# 改成固定欄位，沒有就填 "none"。
SCHEMA: dict = {
    "type": "object",
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                # 先寫原句與理由、最後才給代碼（先想再判）；理由要說清楚「誰對客戶做了什麼」
                "properties": {
                    "quote": {"type": "string"},
                    "reason": {"type": "string"},
                    "code": {"type": "string", "enum": allowed()["codes"]},
                },
                "required": ["quote", "reason", "code"],
            },
        },
        "purpose": {
            "type": "object",
            "properties": {"key": {"type": "string", "enum": [*PURPOSES, "none"]}, "quote": {"type": "string"}},
            "required": ["key", "quote"],
        },
        "relation": {"type": "string", "enum": [*RELATIONS, "none"]},
        "denial": {"type": "boolean"},
        "wants_165": {"type": "boolean"},
        "decision": {"type": "string", "enum": [*DECISIONS, "none"]},
        "affect": {"type": "string", "enum": [*AFFECTS, "none"]},
        "teller_did": {"type": "array", "items": {"type": "string", "enum": list(TELLER_ACTIONS)}},
    },
    "required": ["findings", "purpose", "relation", "denial", "wants_165", "decision", "affect", "teller_did"],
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
3. 只標「有人正在對客戶這樣做」的事。否定句、一般常識、身分介紹、轉述宣導都不算：
   「我知道警察不會叫人匯錢」「電視說警察不會叫人領錢」「我兒子是警察」都不是 AUTHORITY_CLAIM；「我沒有要投資」不是 HIGH_RETURN。
   每個 finding 先寫 quote、再用一句話寫 reason（誰對客戶做了什麼），最後才寫 code；reason 寫不出來就不要標。
4. 拿不準就不要標。寧可漏標，不要亂標。
5. 逐字稿來自語音辨識，可能有錯字（台語常被轉成國語的近音字，例如「監管」可能變成「監控」「堅管」）。請依上下文理解意思，但 quote 仍照原文複製。
6. 客戶轉述家人或本人否認（「他說他沒有要借錢」「他說他沒換電話」）：denial = true，不要因為句子裡提到「借錢」「換電話」就標特徵。
7. 新的一句是「行員」說的：findings 留空、purpose.key 填 none、relation／decision 填 none，只填 teller_did。

## 其他欄位
- purpose：客戶說這筆錢的用途（包括被教的說法），key 從這些選：{purposes}；這句沒提到用途就填 none。
- relation：這筆錢要給誰、收款人是誰，跟客戶的關係（{"、".join(RELATIONS)}）。只是提到家人（「女兒幫我找的師傅」「兒子陪我來」）不算，填 none。
- denial：客戶轉述家人說不認識收款人、沒有要錢、沒有換號碼。
- wants_165：客戶說不會打 165、手機不太會用。
- decision：只有客戶「自己」明確說出今天要不要辦時才填，大部分句子都是 none：
  - withdraw：說了「不匯／不轉／不領／不辦了」（就算後面加「再問問看」也算 withdraw）
  - hold：沒說不辦，只說「考慮一下／回家問家人／明天再來」
  - insist：說「還是要匯」「今天就匯」「要辦」
  轉述別人的催促（「他說三點前一定要轉」）不是客戶的決定，填 none；說明用途、回答問題也填 none。
- affect：客戶這句話透露的情緒（給行員調整說話方式用），從這些選：{"、".join(f"{k}（{v}）" for k, v in AFFECTS.items())}；沒有明顯情緒就填 none。只看客戶自己的感受，轉述別人的情緒不算。有【這句的聲音】時可以參考，但文字跟聲音矛盾時以文字為準；聲音不能拿來標話術特徵。
- teller_did：只有行員說的話才填，行員做到了哪些動作：{actions}。

只輸出一個 JSON 物件，欄位：findings、purpose、relation、denial、wants_165、decision、affect、teller_did。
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
        + (f"\n【這句的聲音】聽起來{ctx.voice}（聲音模型估計，只供判斷 affect）" if ctx.voice else "")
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
    findings = data.get("findings") if isinstance(data.get("findings"), list) else []
    for f in findings:
        if not isinstance(f, dict):
            dropped.append(f"finding: not an object ({str(f)[:20]})")
            continue
        code, quote = str(f.get("code") or ""), str(f.get("quote") or "")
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
    if customer and isinstance(p, dict) and p.get("key") not in (None, "none", ""):
        if p.get("key") in PURPOSES:
            obs.purpose = Purpose(key=p["key"], label=PURPOSES[p["key"]], quote=str(p.get("quote", "")))
        else:
            dropped.append(f"purpose: {p.get('key')}")
    rel = data.get("relation")
    rel = rel if isinstance(rel, str) and rel not in ("none", "") else None
    if customer and rel:
        if rel in RELATIONS and textmatch.contains(t.text, rel, min_len=1):
            obs.relation = rel
        else:
            dropped.append(f"relation: {rel}")
    if customer:
        obs.denial = bool(data.get("denial"))
        obs.wants_165 = bool(data.get("wants_165"))
        d = data.get("decision")
        d = d if isinstance(d, str) and d not in ("none", "") else None
        if d in DECISIONS:
            obs.decision = d
        elif d:
            dropped.append(f"decision: {d}")
        a = data.get("affect")
        a = a if isinstance(a, str) and a not in ("none", "") else None
        if a in AFFECTS:
            obs.affect = a
        elif a:
            dropped.append(f"affect: {a}")
    else:
        did = data.get("teller_did") if isinstance(data.get("teller_did"), list) else []
        obs.teller_did = [a for a in did if isinstance(a, str) and a in TELLER_ACTIONS]
    for f in list(obs.findings):
        rx = REQUIRES.get(f.code)
        if rx and not re.search(rx, t.text):
            obs.findings.remove(f)
            dropped.append(f"{f.code}: turn does not mention the bank")
    if obs.denial and obs.findings:  # 轉述家人否認的句子，不是新的話術
        dropped += [f"{f.code}: denial turn" for f in obs.findings]
        obs.findings = []
    obs.dropped = dropped
    return obs


class LLMAnalyzer:
    name = "llm"

    def __init__(self, provider: Provider, sop: SOP, use_schema: bool = True, max_tokens: int = 800):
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
        if not isinstance(data, dict):
            raise LLMError(f"JSON is not an object from {c.model}")
        obs = verify(ctx, data)
        obs.model, obs.latency_ms = c.model, c.latency_ms
        return obs
