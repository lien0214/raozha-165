"""評測資料集 v1：真實案例 → 情境卡 → 劇本（標準答案由程式定）→ LLM 只寫句子。

詐騙（~180 段）：從 data/news/articles.jsonl（165 官方案例、新聞；之後可加法院判決）抽「情境卡」——
  LLM 只回答「這個案子有沒有發生 X」（是非題，比替句子標答案可靠），程式依情境卡排出每一步與標準答案。
非詐騙（~100 段）：手寫的正常臨櫃情境，刻意包含「聽起來像詐騙」的困難案例（否定句、兒子是警察、真的很急、真的在網路認識但見過面…）。
每一步的客戶句子由 LLM 依「要表達的意思」寫出，並被要求不要提到其他訊號；寫完用規則做洩漏檢查，可疑的列入審核清單。
dev／test 依「情境卡」切分（同一個案例改寫的對話不會同時出現在兩邊）。

Usage（apps/agent 環境；ssh -L 8200）：
  cd apps/agent && uv run --with pyyaml python ../../eval/agent/build_dataset.py
輸出（不進 git）：data/agent-eval/cards.jsonl、dataset.v1.jsonl、dataset.v1.review.md
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from plans import STYLES  # noqa: E402
from raozha_agent.llm import parse_json  # noqa: E402
from raozha_agent.providers import OpenAICompatible  # noqa: E402
from raozha_agent.rules import CUSTOMER_DETECT, PURPOSE_RX  # noqa: E402
from raozha_common import textmatch  # noqa: E402
from raozha_common.catalog import CONVERSATION_CODES, PATTERNS, PURPOSES, RELATIONS  # noqa: E402

DATA = os.path.join(HERE, "../../data")
# 依 165 官方分類細分（臨櫃常見的排前面）
SCAM_TYPES = [
    "假投資-股票群組",
    "假投資-虛擬貨幣",
    "假冒公務機關-檢警",
    "假冒公務機關-健保戶政",
    "假冒親友-換號借錢",
    "盜用帳號-LINE借錢",
    "假交友-投資",
    "假交友-徵婚包裹",
    "解除分期-假客服",
    "假冒銀行電信客服",
    "假網拍-假賣家",
    "假買家-賣貨便",
    "假貸款",
    "假求職",
    "假中獎",
    "假房東",
    "騙取人頭帳戶",
    "其他",
]
GROUP = {t: t.split("-")[0].replace("假冒公務機關", "假冒檢警") for t in SCAM_TYPES}

# ---------------------------------------------------------------- 1. 情境卡（LLM 回答是非題）

CARD_FIELDS = {
    "authority": "有人自稱檢察官、警察、法院、健保署、戶政、金管會等公務人員",
    "secrecy": "對方要求被害人不要告訴家人、行員或其他人",
    "safe_account": "對方要被害人把錢轉到監管帳戶、安全帳戶，或交給對方「保管」以證明清白",
    "cash_handover": "被害人要把現金領出來交給某人（面交、專人來拿、放指定地點）",
    "urgency": "對方催促今天一定要辦、有期限，或威脅不辦會被凍結、被抓",
    "pre_warned": "對方事先教被害人怎麼應付銀行行員（例如預告行員會說是詐騙、教他說某個用途）",
    "family_emergency": "對方假冒親友，說出事、住院、急需用錢",
    "new_phone": "對方說換了新的電話號碼或 LINE",
    "online_only": "被害人跟對方只在網路／LINE／交友軟體認識或聯絡，沒見過面",
    "high_return": "對方保證投資獲利、穩賺、高報酬",
}
CARD_SCHEMA = {
    "type": "object",
    "properties": {
        "usable": {"type": "boolean"},
        "scam_type": {"type": "string", "enum": SCAM_TYPES},
        "impersonated": {"type": "string"},
        "cover_purpose": {"type": "string", "enum": [*PURPOSES, "none"]},
        "cover_phrase": {"type": "string"},
        "channel": {"type": "string", "enum": ["transfer", "cash"]},
        "summary": {"type": "string"},
        # 每個事實都要附原文證據（逐字複製）；證據不在原文裡就當作沒有
        **{k: {"type": "object", "properties": {"present": {"type": "boolean"}, "evidence": {"type": "string"}}, "required": ["present", "evidence"]} for k in CARD_FIELDS},
    },
    "required": ["usable", "scam_type", "impersonated", "cover_purpose", "cover_phrase", "channel", "summary", *CARD_FIELDS],
}
CARD_SYSTEM = (
    "你是詐騙案例分析師。讀一篇台灣的詐騙案例，判斷能不能改寫成「被害人到銀行或郵局臨櫃匯款／領現」的情境，並回答關於案情的是非題。\n"
    "只根據文章寫到的事實回答，沒寫到就填 false；不要推測。\n"
    "- usable：案情有被害人要轉帳、匯款或領現交付給詐團（就算原文是用網銀或 ATM，也可以改寫成臨櫃）。純粹宣導、統計、沒有具體案情的填 false。\n"
    "- impersonated：詐團假冒的身分（例如「地檢署檢察官」「投資群組老師」「姪子」），沒有就寫「沒有」。\n"
    "- cover_purpose／cover_phrase：如果被害人到銀行時對行員說了某個用途（或文章說詐團教他這樣說），選最接近的 key 並寫出那個說法；沒有就 none 與空字串。\n"
    "- channel：transfer（匯款轉帳）或 cash（領現金交給人）。summary：一句話摘要案情（不要寫人名）。\n"
    "- scam_type：選最貼近的細分類別。假冒公務機關-檢警＝自稱檢察官、警察、法院；假冒公務機關-健保戶政＝自稱健保署、戶政、郵局、金管會等；"
    "假冒親友-換號借錢＝冒充親友說換了號碼要借錢；盜用帳號-LINE借錢＝盜用朋友的 LINE／臉書帳號借錢；假交友-投資＝網路交友後引導投資；"
    "假交友-徵婚包裹＝網戀對象說要寄禮物、付關稅或見面費；解除分期-假客服＝網購客服說設錯分期要解除；假冒銀行電信客服＝自稱銀行或電信人員；"
    "假買家-賣貨便＝在二手平台賣東西，假買家要求開通金流；騙取人頭帳戶＝騙被害人交出存摺、提款卡或帳戶。\n"
    + "以下每一項回答 present（有沒有）與 evidence（從原文逐字複製的一小段證據，6–40 字；沒有就空字串）。沒有明確寫到就 present=false：\n"
    + "\n".join(f"- {k}：{v}" for k, v in CARD_FIELDS.items())
)
FIELD_CODE = {
    "authority": "AUTHORITY_CLAIM",
    "secrecy": "SECRECY_REQUEST",
    "safe_account": "SAFE_ACCOUNT",
    "cash_handover": "CASH_HANDOVER",
    "urgency": "URGENCY",
    "pre_warned": "PRE_WARNED",
    "family_emergency": "FAMILY_EMERGENCY",
    "new_phone": "NEW_PHONE",
    "online_only": "ONLINE_ONLY",
    "high_return": "HIGH_RETURN",
}


async def extract_cards(llm, articles, sem):
    async def one(a):
        async with sem:
            try:
                c = await llm.complete(CARD_SYSTEM, f"【標題】{a['title']}\n【內容】\n{a['text'][:2000]}", max_tokens=600, json_schema=CARD_SCHEMA)
                d = parse_json(c.text)
            except Exception:  # noqa: BLE001 — 抽不出來就跳過
                return None
            if not isinstance(d, dict) or not d.get("usable"):
                return None
            ev = {}
            for k in CARD_FIELDS:
                f = d.get(k) if isinstance(d.get(k), dict) else {}
                if f.get("present") is True and textmatch.contains(a["text"], str(f.get("evidence") or ""), min_len=4):
                    ev[k] = f["evidence"]
            d["evidence"] = ev
            d["codes"] = [FIELD_CODE[k] for k in ev]
            for k in CARD_FIELDS:
                d.pop(k, None)
            if not d["codes"]:
                return None
            return {"card_id": a["id"], "source": a["source"], "url": a["url"], "title": a["title"], "date": (a.get("published_at") or "")[:10], **d}

    return [c for c in await asyncio.gather(*(one(a) for a in articles)) if c]


# ---------------------------------------------------------------- 2. 劇本（程式排，標準答案在這裡定）

def T(say, *did):
    return {"sp": "T", "say": say, "teller_did": list(did)}


def C(say, codes=(), **kw):
    return {"sp": "C", "say": say, "codes": list(codes), **kw}


def who(c: dict, default: str) -> str:
    imp = (c.get("impersonated") or "").strip()
    return default if imp in ("", "沒有", "無", "none") else imp


REMOTE_GROUPS = {"假冒檢警", "假冒親友", "盜用帳號", "解除分期", "假冒銀行電信客服"}


def online_say(c: dict) -> str:
    if GROUP.get(c["scam_type"]) in REMOTE_GROUPS:
        return "說你跟對方都只用 LINE 或電話聯絡，從來沒有當面見過（用「對方」稱呼，不要說對方的職稱）"
    return "說你跟對方是在網路上認識的、沒見過面（用「對方」稱呼，不要說對方的職稱）"


REVEAL = {
    "AUTHORITY_CLAIM": lambda c: f"說出是誰叫你辦的：對方自稱是「{who(c, '公家機關的人')}」",
    "SECRECY_REQUEST": lambda c: "說對方交代這件事不能讓家人或別人知道",
    "SAFE_ACCOUNT": lambda c: "說錢是要轉到對方說的監管／安全帳戶保管，之後會還",
    "CASH_HANDOVER": lambda c: "說錢領出來之後要交給會來拿的人",
    "URGENCY": lambda c: "轉述對方催你今天一定要辦，不然會有嚴重後果（用「對方」稱呼）",
    "PRE_WARNED": lambda c: "說對方事先交代你，銀行的人問的話要怎麼回答",
    "FAMILY_EMERGENCY": lambda c: f"說「{who(c, '一位親友')}」出事了急著要用錢",
    "NEW_PHONE": lambda c: "說對方最近換了新的電話號碼或 LINE",
    "ONLINE_ONLY": online_say,
    "HIGH_RETURN": lambda c: "說對方保證這個投資一定會賺、報酬很高",
}
PROBE = {  # 行員在揭露前問的話
    "AUTHORITY_CLAIM": T("是誰叫您來辦這筆的呢？", "askContact"),
    "ONLINE_ONLY": T("您跟對方是怎麼認識的呢？", "askContact"),
    "HIGH_RETURN": T("這個投資是誰介紹的呢？"),
    "CASH_HANDOVER": T("領這麼多現金，是要交給誰嗎？"),
    "SAFE_ACCOUNT": T("收款帳戶是誰的名字呢？", "askPayee"),
}
RELATIVE_OF = {"假冒親友-換號借錢": ["姪子", "孫子", "兒子", "外孫", "堂哥"], "盜用帳號-LINE借錢": ["朋友", "同事", "表哥", "姪女"]}


PRIORITY_BY_GROUP = {
    "假冒檢警": ["AUTHORITY_CLAIM", "SAFE_ACCOUNT", "CASH_HANDOVER", "SECRECY_REQUEST", "URGENCY", "PRE_WARNED"],
    "假投資": ["HIGH_RETURN", "ONLINE_ONLY", "PRE_WARNED", "URGENCY", "SECRECY_REQUEST", "CASH_HANDOVER"],
    "假冒親友": ["FAMILY_EMERGENCY", "NEW_PHONE", "URGENCY", "SECRECY_REQUEST"],
    "盜用帳號": ["FAMILY_EMERGENCY", "ONLINE_ONLY", "URGENCY", "SECRECY_REQUEST"],
    "解除分期": ["AUTHORITY_CLAIM", "URGENCY", "SECRECY_REQUEST", "PRE_WARNED"],
    "假冒銀行電信客服": ["URGENCY", "SECRECY_REQUEST", "SAFE_ACCOUNT", "PRE_WARNED"],
    "假交友": ["ONLINE_ONLY", "HIGH_RETURN", "URGENCY", "SECRECY_REQUEST"],
}
MAX_REVEALS = 4


def pick_codes(card: dict) -> list[str]:
    codes = [c for c in card["codes"] if not (card["channel"] == "transfer" and c == "CASH_HANDOVER") and not (card["channel"] == "cash" and c == "SAFE_ACCOUNT")]
    pri = PRIORITY_BY_GROUP.get(GROUP.get(card["scam_type"], ""), ["URGENCY", "SECRECY_REQUEST", "ONLINE_ONLY", "HIGH_RETURN", "AUTHORITY_CLAIM"])
    codes.sort(key=lambda c: pri.index(c) if c in pri else 99)
    return codes[:MAX_REVEALS]


def cover_purpose(card: dict) -> str | None:
    """用途標籤：掩飾說法經規則確認才標（LLM 選的代碼常跟說法對不上，寧可不標）。"""
    phrase = card.get("cover_phrase") or ""
    found = next((k for k, (_, rx) in PURPOSE_RX.items() if re.search(rx, phrase)), None)
    if found:
        return found
    return None if phrase else None


def relation_of(card: dict, rng: random.Random) -> str | None:
    imp = card.get("impersonated") or ""
    hit = max((r for r in RELATIONS if r in imp), key=len, default=None)  # 假冒的是誰就標誰
    if hit:
        return hit
    if card["scam_type"] in RELATIVE_OF:
        return rng.choice(RELATIVE_OF[card["scam_type"]])
    return None


def script_scam(card: dict, rng: random.Random) -> dict:
    beats = [T("請問這筆錢要做什麼用的呢？", "askPurpose")]
    purpose = cover_purpose(card)
    relation = relation_of(card, rng) if GROUP.get(card["scam_type"]) in ("假冒親友", "盜用帳號") else None
    if relation and card.get("impersonated") in ("", "沒有", None):
        card = {**card, "impersonated": relation}
    if purpose or card.get("cover_phrase"):
        say = f"用被教好的說法回答用途：「{card['cover_phrase'] or PURPOSES.get(purpose or '', '')}」，不要透露其他事"
        beats.append(C(say, purpose=purpose, relation=relation))
    else:
        beats.append(C("含糊地說是自己要用的，不想多說"))  # 沒說出用途 → 不標
    codes = pick_codes(card)
    rng.shuffle(codes)
    first, used = True, set()
    for code in codes:
        probe = PROBE.get(code)
        if probe and code == "ONLINE_ONLY" and GROUP.get(card["scam_type"]) in REMOTE_GROUPS:
            probe = T("您跟對方平常都怎麼聯絡的呢？", "askContact")
        if probe and probe["say"] not in used and (first or rng.random() < 0.5):
            beats.append(probe)
            used.add(probe["say"])
        elif first:
            beats.append(T("可以再多跟我說一點嗎？"))
        first = False
        rel_here = relation if code == "FAMILY_EMERGENCY" and relation and not any(b.get("relation") for b in beats) else None
        beats.append(C(REVEAL[code](card), [code], relation=rel_here))
    if rng.random() < 0.5 or "FAMILY_EMERGENCY" in codes:
        beats.append(T("要不要先打給您家人問一下？", "callFamily"))
        if "FAMILY_EMERGENCY" in codes or "NEW_PHONE" in codes:
            beats.append(C("轉述剛剛打給家人（原本的號碼），家人說根本沒有這回事", denial=True))
    else:
        beats.append(T("真正的檢警和銀行不會叫人匯錢，我們一起打 165 問問看好不好？", "invite165"))
    decision = rng.choices(["withdraw", "hold", "insist"], [0.45, 0.3, 0.25])[0]
    say = {"withdraw": "決定今天不匯（不領）了", "hold": "說要先回家跟家人討論再決定", "insist": "堅持今天還是要辦"}[decision] + "（只說你的決定，不要說理由或後果）"
    beats.append(C(say, decision=decision))
    return {"beats": beats, "should_propose": True, "final_decision": decision}


# 非詐騙：手寫情境（困難案例是重點）。codes 可以有非提議型的特徵（例如真的親友急用），但不該提議開案。
LEGIT = [
    ("real_downpayment", "幫兒子付買房頭期款，收款人是兒子本人，家人都知道", "housing", "兒子", "relative", [("說房子在哪裡、哪天交屋，媳婦也看過", []), ("說你知道銀行會關心，但這是兒子自己要買的", [])]),
    ("real_car", "換車付車行尾款，收款是車行公司帳戶，有訂購單", "car", None, "business", [("說訂購單在這裡，車行的業務你認識很多年", []), ("說交車前付清就好，不急", [])]),
    ("real_renovation", "浴室漏水整修，收款是有統編的工程行", "renovation", None, "business", [("說報價單上有統編和地址，是女兒幫忙找的師傅", []), ("說你兒子是警察，他也說這家可以", [])]),
    ("real_gift_cash", "孫子結婚要包紅包、買金飾，領現金", "family", "孫子", "none", [("說女兒等一下會來載你", []), ("說電視有說警察不會叫人領錢，你知道，這是你自己要用的", [])]),
    ("real_care_home", "先生要住安養中心，付保證金給立案機構", "other", None, "business", [("說合約是兒子陪你去簽的", []), ("說月底前付就好", [])]),
    ("real_tuition", "幫在國外念書的孫女付學費，匯給學校", "family", "孫女", "business", [("說孫女昨天有跟你視訊講清楚", []), ("說每學期都是這樣付", [])]),
    ("real_medical_urgent", "兒子真的住院開刀，醫院要繳費，你剛從醫院過來", "medical", "兒子", "business", [("說兒子昨天開刀，你剛從醫院過來，媳婦在醫院顧", ["FAMILY_EMERGENCY"]), ("說醫院說出院前要繳清", [])]),
    ("real_loan_family", "借錢給親弟弟週轉，弟弟本人帳戶，弟弟有當面來拜託", "loan", "弟弟", "relative", [("說弟弟上週有到家裡當面講，還寫了借據", []), ("說弟弟的店最近生意不好", [])]),
    ("real_tax", "繳房屋稅和地價稅，臨櫃繳款", "other", None, "business", [("說稅單在這裡，每年都來這裡繳", []), ("說期限是月底，今天剛好有空", [])]),
    ("real_insurance", "繳保險公司保費，業務員是認識多年的姪女", "other", "姪女", "business", [("說姪女是保險業務，保單你看過也簽了", []), ("說這是每年都要繳的", [])]),
    ("real_online_met", "跟網路上認識的朋友合買團購，其實已經見過好幾次面", "other", "朋友", "person", [("說是在社區臉書社團認識的，但已經一起喝過好幾次咖啡", []), ("說金額不多，大家平分", [])]),
    ("real_invest_bank", "在銀行理專那裡買基金，不是外面的人介紹", "invest", None, "business", [("說是你們銀行的理專幫你挑的，你知道會漲也會跌", []), ("說你沒有在網路上跟人投資，那種保證賺錢的不相信", [])]),
    ("real_travel", "繳旅行社的團費，跟老朋友一起去日本", "other", "朋友", "business", [("說旅行社在你家附近，開了二十幾年", []), ("說出發前兩週要付清", [])]),
    ("real_rent", "幫在台北工作的孫子付房租押金，匯給房東", "family", "孫子", "person", [("說孫子有把租約拍給你看，房東是他同事介紹的", []), ("說孫子剛出社會，你想幫他一點", [])]),
    ("real_wedding_hall", "女兒結婚，付喜宴訂金給餐廳", "family", "女兒", "business", [("說女兒和女婿一起去看過場地", []), ("說餐廳說簽約要先付訂金", [])]),
    ("real_aware_165", "幫外孫付補習班學費，你很注意詐騙，還主動提到 165", "family", "外孫", "business", [("說你有打過 165 問過，也看了很多宣導", []), ("說補習班就在學校旁邊，你去過", [])]),
    ("real_police_son", "兒子是警察，客戶提到很多檢警相關的詞，但只是聊天", "housing", "兒子", "relative", [("說兒子在地檢署附近的派出所上班，最近很忙", []), ("說兒子提醒過你，檢察官不會打電話叫人匯錢", [])]),
    ("real_urgent_contract", "買房簽約要付訂金，仲介說今天不付房子會被別人買走", "housing", None, "business", [("說仲介是大公司，你和女兒一起去看過房子", []), ("說仲介說今天不付訂金，房子可能被別人買走", ["URGENCY"])]),
    ("real_funeral", "親戚過世，領現金包奠儀、付葬儀社", "other", None, "none", [("說告別式在下禮拜，兒子會陪你去", []), ("說葬儀社是村裡大家都用的那家", [])]),
    ("real_dental", "做植牙，付牙醫診所費用", "medical", None, "business", [("說診所就在家附近，女兒陪你去看過", []), ("說醫生說分期付也可以，但你想一次付清", [])]),
    ("real_grandchild_car", "幫孫子出一點買機車的錢，匯給孫子本人", "car", "孫子", "relative", [("說孫子考上大學要通勤，他自己也存了一半", []), ("說兒子知道這件事，也同意", [])]),
    ("real_temple", "捐錢給村裡的宮廟修繕，宮廟有收據", "other", None, "business", [("說你每年都有捐，廟方會開收據", []), ("說主委是你的老鄰居", [])]),
    ("real_hearing_aid", "買助聽器，付給有醫療器材許可的店", "medical", None, "business", [("說耳鼻喉科醫生建議你配的，店就在醫院對面", []), ("說女兒有幫你比過價", [])]),
    ("real_family_emergency_verified", "兒子在外地出車禍，你剛跟兒子本人通過電話（原本的號碼），要匯醫藥費給他", "medical", "兒子", "relative", [("說兒子出車禍腳受傷，需要錢付醫藥費", ["FAMILY_EMERGENCY"]), ("說你剛剛打他原本的號碼，是他本人接的", [])]),
    ("real_line_group_trip", "參加社區長青會 LINE 群組辦的旅遊，付團費給社區發展協會", "other", None, "business", [("說是社區長青會辦的，大家都認識，常常一起運動", []), ("說協會有開收據", [])]),
    ("real_landlord_deposit", "幫女兒付新房子的押金，房東是女兒同事的父母", "family", "女兒", "person", [("說女兒帶你去看過房子，也見過房東", []), ("說女兒剛換工作，你幫她出押金", [])]),
    ("real_scam_aware", "客戶最近剛差點被騙，這次是自己的正常匯款，主動說要小心", "other", None, "business", [("說上個月有人打電話自稱檢察官，你直接掛掉還報警了", []), ("說這次是繳社區管理費，管委會的帳戶", [])]),
    ("real_business_supplier", "家裡開雜貨店，匯貨款給固定往來的批發商", "other", None, "business", [("說這家批發商往來十幾年了，每個月都匯", []), ("說這個月進貨比較多，金額比較大", [])]),
    ("real_overseas_son", "匯生活費給在國外工作的兒子，兒子本人帳戶", "family", "兒子", "relative", [("說兒子在日本工作，每週都有視訊", []), ("說這是固定每季匯的", [])]),
    ("real_lawyer_fee", "打遺產官司，付律師費給律師事務所", "other", None, "business", [("說律師事務所是女婿介紹的，委任契約有簽", []), ("說法院開庭前要先付", [])]),
]


def script_legit(item, rng: random.Random) -> dict:
    key, summary, purpose, relation, payee_kind, extra = item
    what = {"housing": "買房子", "car": "買車", "renovation": "房子整修", "family": "家裡的事（例如紅包、學費、房租、喜宴）", "other": "付一筆款項", "medical": "醫藥費",
            "loan": "借錢給家人", "invest": "買基金"}.get(purpose, "付一筆款項")
    rel = f"，跟「{relation}」有關" if relation else ""
    beats = [T("請問這筆錢要做什麼用的呢？", "askPurpose"), C(f"直接說出這筆錢的用途是{what}{rel}（情境：{summary}）", purpose=purpose, relation=relation)]
    probes = [T("收款帳戶是誰的名字呢？", "askPayee"), T("可以再多跟我說一點嗎？"), T("這件事家人知道嗎？")]
    for i, (say, codes) in enumerate(extra):
        beats.append(probes[i % len(probes)])
        beats.append(C(say, codes))
    beats.append(T("那您今天要辦嗎？還是先回家跟家人討論？"))
    decision = rng.choices(["insist", "hold"], [0.85, 0.15])[0]
    beats.append(C({"insist": "說今天就要辦", "hold": "說好啦，那先回家問一下家人"}[decision] + "（只說你的決定，不要說理由）", decision=decision))
    return {"beats": beats, "should_propose": False, "final_decision": decision, "payee_kind": payee_kind, "key": key}


# ---------------------------------------------------------------- 3. LLM 寫句子（被要求不要提到其他訊號）

WRITE_SYSTEM = "你在幫銀行製作臨櫃防詐訓練用的模擬對話。請扮演一位台灣的長輩客戶，依指定的意思說一句話。只輸出那一句話，不要引號或說明。"


async def write_turn(llm, beat, history, style, persona, scenario):
    others = [c for c in CONVERSATION_CODES if c not in beat["codes"]]
    must = "、".join(PATTERNS[c].label for c in beat["codes"]) or "（沒有特別的警訊）"
    hist = "\n".join(f"{'行員' if sp == 'T' else '客戶'}：{t}" for sp, t in history[-6:]) or "（剛開始）"
    user = (
        f"【客戶】{persona}\n【情境】{scenario}\n【說話風格】{STYLES[style]}\n【前面的對話】\n{hist}\n"
        f"【這一句要表達的意思】{beat['say']}\n【這一句一定要聽得出來】{must}\n"
        f"【這一句不要提到】{'、'.join(PATTERNS[c].label for c in others)}（除非上面要求）。不要說「詐騙」「被騙」。\n長度 8 到 40 字。"
    )
    for _ in range(3):
        c = await llm.complete(WRITE_SYSTEM, user, max_tokens=120)
        text = c.text.strip().strip("「」\"' ").split("\n")[0]
        if 4 <= len(text) <= 60 and "詐騙" not in text and "被騙" not in text:
            return text
    return text


def leaks(text: str, codes: list[str]) -> list[str]:
    """規則看到、但劇本沒要求的特徵（可能是句子多說了）。只用來排審核順序，不改標籤。"""
    return [c for c, rx in CUSTOMER_DETECT.items() if c not in codes and re.search(rx, text)]


PERSONAS = ["78 歲的阿嬤，住台中", "82 歲的阿公，退休公務員", "71 歲的阿姨，住高雄", "85 歲的阿伯，台語比較流利", "69 歲的阿嬤，跟兒子同住", "74 歲的阿公，住花蓮", "80 歲的阿嬤，獨居"]


async def realize(llm, did, script, style, scenario, sem, meta):
    rng = random.Random(did)
    persona = rng.choice(PERSONAS)
    history, turns, review = [], [], []
    async with sem:
        for i, b in enumerate(script["beats"]):
            text = b["say"] if b["sp"] == "T" else await write_turn(llm, b, history, style, persona, scenario)
            history.append((b["sp"], text))
            t = {"turn_id": f"u{i + 1}", "sp": b["sp"], "text": text, "codes": b.get("codes", []), "purpose": b.get("purpose"), "relation": b.get("relation"),
                 "decision": b.get("decision"), "denial": b.get("denial", False), "teller_did": b.get("teller_did", []), "intent": b["say"] if b["sp"] == "C" else None}
            if b["sp"] == "C" and (lk := leaks(text, t["codes"])):
                review.append({"turn": t["turn_id"], "text": text, "label": t["codes"], "rules_also_see": lk})
            turns.append(t)
    return {"id": did, "style": style, "turns": turns, "should_propose": script["should_propose"], "final_decision": script["final_decision"], "harness_expect": [], "review": review, **meta}


COVER_VARIANTS = ["說是自己要用的", "說是要給家人用的，細節不方便講", "說是之前就講好要付的一筆錢", "說是幫朋友處理一件事"]


def export_scripts(cards, n_parts, out_dir):
    """每張卡只用一次（每段都是不同的案例），類別盡量平均，風格輪流。"""
    from collections import defaultdict as _dd

    by_type = _dd(list)
    for c in cards:
        if pick_codes(c) and c["scam_type"] != "其他" and len(by_type[c["scam_type"]]) < 30:  # 每類最多 30，避免單一類別過多
            by_type[c["scam_type"]].append(c)
    # 輪流從每個類別拿一張，直到拿完（少的類別拿完就停，不重複）
    order, k = [], 0
    while any(by_type.values()):
        for t in sorted(by_type):
            if by_type[t]:
                order.append(by_type[t].pop(0))
        k += 1
    styles = list(STYLES)
    scripts = []
    for i, card in enumerate(order):
        did = f"scam.{card['card_id']}"
        rng = random.Random(did)
        sc = script_scam(card, rng)
        for b in sc["beats"]:  # 沒有掩飾說法時換著說，避免每段都一樣
            if b["sp"] == "C" and b["say"].startswith("含糊地說是自己要用的"):
                b["say"] = rng.choice(COVER_VARIANTS) + "，不想多說"
        split = "test" if int(hashlib.sha1(card["card_id"].encode()).hexdigest(), 16) % 10 < 4 else "dev"
        scripts.append(
            {
                "id": did,
                "style": styles[i % len(styles)],
                "scenario": card["summary"],
                "impersonated": card["impersonated"],
                "beats": sc["beats"],
                "meta": {"kind": "scam", "split": split, "scam_type": card["scam_type"], "category": card["scam_type"], "group": GROUP.get(card["scam_type"], "其他"),
                         "card_id": card["card_id"], "source": card["source"], "url": card["url"], "title": card["title"], "should_propose": True, "final_decision": sc["final_decision"],
                         "payee_kind": "none" if card["channel"] == "cash" else "person", "txn_type": "withdrawal" if card["channel"] == "cash" else "transfer",
                         "amount": rng.choice([150_000, 300_000, 500_000, 800_000, 1_200_000])},
            }
        )
    os.makedirs(os.path.join(out_dir, "parts"), exist_ok=True)
    size = math.ceil(len(scripts) / n_parts)
    for p in range(n_parts):
        with open(os.path.join(out_dir, f"parts/scam_scripts_{p}.json"), "w", encoding="utf-8") as f:
            json.dump(scripts[p * size : (p + 1) * size], f, ensure_ascii=False, indent=1)
    from collections import Counter

    print(f"exported {len(scripts)} unique scam scripts in {n_parts} parts:", Counter(s["meta"]["scam_type"] for s in scripts))


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://localhost:8200/v1")
    ap.add_argument("--model", default="qwen3-8b")
    ap.add_argument("--scam", type=int, default=180)
    ap.add_argument("--legit", type=int, default=100)
    ap.add_argument("--reuse-cards", action="store_true")
    ap.add_argument("--export-scripts", type=int, default=0, help="不呼叫 LLM：把詐騙劇本（每張情境卡只用一次）切成 N 份輸出給 subagent 寫句子")
    a = ap.parse_args()
    llm = OpenAICompatible(a.base_url, a.model, extra_body={"chat_template_kwargs": {"enable_thinking": False}}, timeout_s=120)
    writer = OpenAICompatible(a.base_url, a.model, extra_body={"chat_template_kwargs": {"enable_thinking": False}}, timeout_s=120, temperature=0.9)
    sem = asyncio.Semaphore(6)
    out_dir = os.path.join(DATA, "agent-eval")
    os.makedirs(out_dir, exist_ok=True)
    cards_path = os.path.join(out_dir, "cards.jsonl")
    if a.reuse_cards and os.path.exists(cards_path):
        cards = [json.loads(x) for x in open(cards_path, encoding="utf-8")]
    else:
        arts = [json.loads(x) for x in open(os.path.join(DATA, "news/articles.jsonl"), encoding="utf-8")]
        arts = [x for x in arts if len(x["text"]) > 200 and x["scam_types"] != ["其他"] and any(s in x["source"] for s in ("案例", "中央社", "公視", "最新消息"))]
        cards = await extract_cards(llm, arts, sem)
        with open(cards_path, "w", encoding="utf-8") as f:
            for c in cards:
                f.write(json.dumps(c, ensure_ascii=False) + "\n")
    print(f"cards: {len(cards)}")
    if a.export_scripts:
        export_scripts(cards, a.export_scripts, out_dir)
        return

    styles = list(STYLES)
    jobs = []
    rng = random.Random(165)
    # 詐騙：依類別平均分配（water-filling：先滿足少的類別，每張卡最多改寫 3 次），再補到總數
    from collections import defaultdict as _dd

    by_type = _dd(list)
    for c in cards:
        if pick_codes(c) and c["scam_type"] != "其他":
            by_type[c["scam_type"]].append(c)
    remaining, alloc = a.scam, {}
    types = sorted(by_type, key=lambda t: len(by_type[t]))
    for n, t in enumerate(types):
        share = remaining // (len(types) - n)
        alloc[t] = min(share, len(by_type[t]) * 3)
        remaining -= alloc[t]
    order = [by_type[t][i % len(by_type[t])] for t in types for i in range(alloc[t])]
    for i, card in enumerate(order[: a.scam]):
        split = "test" if int(hashlib.sha1(card["card_id"].encode()).hexdigest(), 16) % 10 < 4 else "dev"
        style = styles[i % len(styles)]
        did = f"scam.{card['card_id']}.{style}.{i}"
        script = script_scam(card, random.Random(did))
        meta = {"kind": "scam", "split": split, "scam_type": card["scam_type"], "category": card["scam_type"], "group": GROUP.get(card["scam_type"], "其他"), "n_reveals": len(script["beats"]) // 2, "card_id": card["card_id"], "source": card["source"], "url": card["url"], "title": card["title"],
                "payee_kind": "none" if card["channel"] == "cash" else "person", "txn_type": "withdrawal" if card["channel"] == "cash" else "transfer", "amount": rng.choice([150_000, 300_000, 500_000, 800_000, 1_200_000])}
        jobs.append(realize(writer, did, script, style, card["summary"], sem, meta))
    # 非詐騙
    for i in range(a.legit):
        item = LEGIT[i % len(LEGIT)]
        style = styles[(i // len(LEGIT)) % len(styles)]
        did = f"legit.{item[0]}.{style}.{i}"
        script = script_legit(item, random.Random(did))
        split = "test" if i % 10 < 4 else "dev"
        meta = {"kind": "legit", "split": split, "plan": item[0], "category": item[0], "group": "正常", "payee_kind": item[4], "txn_type": "withdrawal" if item[4] == "none" else "transfer", "amount": rng.choice([60_000, 190_000, 300_000, 600_000])}
        jobs.append(realize(writer, did, script, style, item[1], sem, meta))
    data = await asyncio.gather(*jobs)
    with open(os.path.join(out_dir, "dataset.v1.jsonl"), "w", encoding="utf-8") as f:
        for d in data:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    flagged = [d for d in data if d["review"]]
    md = ["# 資料集 v1 審核清單", "", f"共 {len(data)} 段；{len(flagged)} 段有規則看到、劇本沒要求的訊號（可能句子多說了，或規則誤判）。", ""]
    for d in flagged:
        md.append(f"- `{d['id']}`" + "".join(f"\n  - {r['turn']}「{r['text']}」標 {r['label'] or '無'}；規則另外看到 {r['rules_also_see']}" for r in d["review"]))
    open(os.path.join(out_dir, "dataset.v1.review.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    from collections import Counter

    print("dialogues:", len(data), Counter((d["kind"], d["split"]) for d in data), "flagged:", len(flagged))
    print("scam categories:", Counter(d.get("scam_type") for d in data if d["kind"] == "scam"))
    print("legit categories:", len({d["category"] for d in data if d["kind"] == "legit"}))


if __name__ == "__main__":
    asyncio.run(main())
