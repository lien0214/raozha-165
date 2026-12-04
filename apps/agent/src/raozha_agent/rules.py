"""規則版的理解：正則表達式，毫秒級、結果固定、零成本。

角色：LLM 的備援與比較基準；hybrid 模式下先給即時結果，LLM 再補。
已知極限：只認得寫好的說法；分不出否定句（「我知道警察不會叫人匯錢」也會命中）。
"""

from __future__ import annotations

import re

from raozha_common.catalog import BANNED_WORDS, RELATIONS
from raozha_common.observation import Finding, Observation, Purpose, TurnContext

CUSTOMER_DETECT: dict[str, str] = {
    "AUTHORITY_CLAIM": r"檢察官|檢查官|地檢署|地見署|警察|警官|法官|法院|調查局|書記官|檢警",
    "SECRECY_REQUEST": r"不能(跟|和|告訴|讓)[^，。]{0,6}(講|說|知道)|不能講|不能說|不要(跟|告訴|讓)[^，。]{0,6}(家人|別人|兒子|女兒|孫|知道)|保密|偵查不公開",
    "SAFE_ACCOUNT": r"監管帳戶|安全帳戶|保管帳戶|公證帳戶|監管|監關|監控帳戶|堅管",
    "PRE_WARNED": r"(銀行|行員)[^。]{0,8}(說|講)[^。]{0,6}(被騙|詐騙)|不要理(銀行|行員)",
    "URGENCY": r"今天一定|今天就要|馬上|立刻|三點前|來不及|不然[^。]{0,6}凍結|會被凍結",
    "CASH_HANDOVER": r"領(現金|出來)[^。]{0,10}(交給|拿給)|專人[^。]{0,4}(保管|來拿|來收|收)|派人[^。]{0,4}(來拿|來收)",
    "FAMILY_EMERGENCY": r"住院|出事|車禍|急用|急著用|周轉|週轉|病危",
    "NEW_PHONE": r"換(了)?(新)?(電話|號碼|手機)|新號碼",
    "ONLINE_ONLY": r"(網路|LINE|line|臉書|網上|交友)[^。]{0,6}(認識|朋友)|沒見過面|沒有見過",
    "HIGH_RETURN": r"保證[^，。]{0,8}(獲利|賺)|穩賺|獲利[^。]{0,4}(成|倍)|老師[^。]{0,6}(報|明牌|帶)|內線",
}
PURPOSE_RX: dict[str, tuple[str, str]] = {
    "housing": ("買房", r"買房|房子|頭期款|購屋"),
    "renovation": ("裝修", r"裝修|裝潢|修繕|浴缸|整修"),
    "invest": ("投資", r"投資|股票|基金|加碼"),
    "loan": ("借錢周轉", r"借錢|借他|借給|周轉|週轉"),
    "family": ("家用", r"學費|紅包|生活費|家用"),
    "car": ("買車", r"買車|換車"),
    "safe_account": ("監管帳戶", r"監管帳戶|安全帳戶|保管"),
    "customs": ("關稅／運費", r"關稅|包裹|海關|運費"),
}
RELATIONS_RX = "|".join(RELATIONS)  # 長的寫在前面（外孫女在外孫前面）
DENIAL_RX = r"不認識|沒有要|沒有借|根本沒有|他說沒有|沒換|沒有換"
DECISION_RX: dict[str, str] = {
    "withdraw": r"不(要)?匯了|先不要匯|今天不匯|不匯|不要領了|不領了|算了",
    "hold": r"回家(問|跟|和)|先問(我)?(女兒|兒子|家人)|明天再來|考慮一下|想一想",
    "insist": r"還是要匯|一定要匯|我要匯|還是要領|一定要領",
}
# 客戶的情緒（文字）：給行員應對提示用，不是詐騙判斷
AFFECT_RX: dict[str, str] = {
    "fear": r"(好|很|會)?(怕|害怕|驚)|擔心|緊張|嚇(死|到)|會不會被(抓|關|凍結|告)|怎麼辦",
    "irritated": r"快一點|快點|是不是(懷疑|不相信|不信任)我|不要再問|一直問|很煩|囉嗦|我自己的錢|為什麼要問|不耐煩",
    "sad": r"我怎麼(這麼|那麼)?(笨|傻|糊塗)|好丟臉|都是我(的錯)?|對不起|我是不是被騙|想哭|好難過",
    "confused": r"什麼意思|聽不懂|聽無|我不知道你在說|再說一次|蛤[？?]?$|搞不清楚|不太懂",
}
WANT_165_RX = r"165[^。]{0,6}(怎麼打|要怎麼|不會打)|手機不(太)?會用|不會打電話"
TELLER_RX: dict[str, str] = {
    "askPurpose": r"(做什麼|什麼用|用途|要做什麼|原因|為什麼要|為什麼想)",
    "askContact": r"(怎麼|如何)[^。]{0,6}(聯絡|聯繫|打來|認識)",
    "askPayee": r"(誰的|戶名|是誰|名字)",
    "invite165": r"165",
    "callFamily": r"(打給|打電話給|直接問|問一下)[^。]{0,4}(外孫|孫|兒子|女兒|家人|姪子|堂哥|他)",
    "reassure": r"例行|每(一)?位(客戶)?都|不是針對|流程(跑|走)完|最近[^。]{0,6}(案件|很多)",
}
BANNED_RX = "|".join(map(re.escape, BANNED_WORDS))
RISK_RX = "|".join(f"(?:{rx})" for rx in CUSTOMER_DETECT.values())
GOOD_RX = rf"{DECISION_RX['withdraw']}|{DECISION_RX['hold']}|{DENIAL_RX}|165"


def find(pattern: str, text: str) -> bool:
    return re.search(pattern, text) is not None


class RuleAnalyzer:
    name = "rules"

    def analyze(self, ctx: TurnContext) -> Observation:
        t = ctx.turn
        text = t.text
        obs = Observation(turn_id=t.turn_id, by="rules")
        if t.sp == "T":
            obs.teller_did = [k for k, rx in TELLER_RX.items() if find(rx, text)]
            obs.banned = find(BANNED_RX, text)
            return obs
        obs.findings = [Finding(code=c, quote=text) for c, rx in CUSTOMER_DETECT.items() if find(rx, text)]
        pur = next(((k, lbl) for k, (lbl, rx) in PURPOSE_RX.items() if find(rx, text)), None)
        if pur:
            obs.purpose = Purpose(key=pur[0], label=pur[1], quote=text)
        m = re.search(RELATIONS_RX, text)
        obs.relation = m.group(0) if m else None
        obs.denial = find(DENIAL_RX, text)
        obs.wants_165 = find(WANT_165_RX, text)
        # 先看堅持，避免「還是要匯」被「不匯」誤判
        obs.decision = next((k for k in ("insist", "hold", "withdraw") if find(DECISION_RX[k], text)), None)  # type: ignore[assignment]
        # 情緒：先看比較具體的（自責、不耐煩、聽不懂），最後才是害怕（「怕」很常出現）
        obs.affect = next((k for k in ("sad", "irritated", "confused", "fear") if find(AFFECT_RX[k], text)), None)  # type: ignore[assignment]
        return obs
