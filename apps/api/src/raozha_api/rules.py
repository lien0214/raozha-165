"""harness 用的固定內容：特徵說明、提示與追問（來自 SOP）、示範案例、結案選項、逐字稿標色。

「理解對話」在 apps/agent（規則或 LLM），輸出 Observation；這裡不再做偵測。
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass

from raozha_agent.rules import BANNED_RX as BANNED
from raozha_agent.rules import GOOD_RX as _GOOD_RX
from raozha_agent.rules import RISK_RX as _RISK_RX
from raozha_common import catalog as _catalog
from raozha_common import sop as _sop

# ---------------------------------------------------------------- 特徵、提示、追問（正本在 apps/common）
# 理解對話的規則（正則）已搬到 apps/agent（raozha_agent.rules）；這裡只留 harness 與畫面需要的東西。

PATTERNS: dict[str, tuple[str, str]] = {
    c: (p.label, p.source) for c, p in _catalog.PATTERNS.items()
}  # code: (說明, 來源)
TRIGGER_SRC = _catalog.TRIGGER_SRC
PROPOSE_ON = _catalog.PROPOSE_ON  # 這些特徵一出現，AI 就提議開案
TELLER_DID: dict[str, tuple[str]] = {k: (v,) for k, v in _catalog.TELLER_ACTIONS.items()}

SOP = _sop.load()
CUES: dict[str, tuple[str, str, str]] = {c: (r.cue.cls, r.cue.tag, r.cue.text) for c, r in SOP.responses.items()}
ASKS: dict[str, list[str]] = {c: r.asks for c, r in SOP.responses.items() if r.asks}

# 依 165 公開宣導手法改寫的示範案例（非真實報導）
NEWS_SRC = "示範新聞・依 165 公開宣導手法改寫，非真實報導"


@dataclass(frozen=True)
class NewsCase:
    id: str
    type: str
    date: str
    title: str
    p: tuple[str, ...]
    body: tuple[str, ...]


CASES: tuple[NewsCase, ...] = (
    NewsCase(
        "K-031",
        "假冒檢警",
        "2026-11-18",
        "七旬婦接「檢察官」來電要求解約定存匯「監管帳戶」　行員陪同撥 165 保住 120 萬",
        (
            "AUTHORITY_CLAIM",
            "SECRECY_REQUEST",
            "SAFE_ACCOUNT",
            "TD_TERMINATION",
            "ON_CALL",
            "PRE_WARNED",
            "MULE_SIGNALS",
        ),
        (
            "一名 72 歲的婦人日前接到自稱「地檢署檢察官」的來電，對方表示她的帳戶被歹徒拿去洗錢，案子還在偵查中，要求她把名下定存解約，再把錢匯到檢察官指定的「監管帳戶」，等查清楚就會退還。",
            "對方再三交代，這件事屬於偵查不公開，不能告訴任何家人，否則會被當成共犯。對方還事先提醒她：「銀行的人可能會說你被騙，不要理他們，他們不知道案情。」",
            "婦人到銀行臨櫃辦理時，手機一直保持通話。行員發現她要匯款的帳戶是第一次往來，便關心詢問用途。婦人一開始說是要給孫子買房，後來才說出「檢察官」的事。",
            "行員沒有直接反駁，而是陪著她用櫃台電話撥打 165 反詐騙諮詢專線。專員向她說明，檢察官、警察都不會用電話辦案，也不會要求民眾匯款或交付現金。",
            "婦人聽完後決定不匯款，120 萬元的存款保住了。她說：「對方講得很像真的，還好有先問清楚。」",
        ),
    ),
    NewsCase(
        "K-027",
        "假冒檢警",
        "2026-10-30",
        "假警察要求領現金交「專人保管」　八旬翁臨櫃被勸阻",
        ("AUTHORITY_CLAIM", "SECRECY_REQUEST", "CASH_HANDOVER", "URGENCY", "ON_CALL"),
        (
            "一名 81 歲的老先生接到自稱警察的電話，對方說他的存款「不安全」，可能被盜領，要他先把錢領出來，交給會到家裡的「專人」代為保管。",
            "對方一直催促，說今天下午三點前一定要辦好，而且不能告訴任何人，連子女也不行。老先生到銀行要領 60 萬元現金，過程中電話都沒有掛斷。",
            "行員注意到他神情緊張、一直看著手機，便請他先坐下來休息。行員陪他打了 165 確認，專員說明警察不會派人到家裡收錢。",
            "老先生最後沒有領出現金，並由行員協助聯絡他的兒子到場陪同。",
        ),
    ),
    NewsCase(
        "K-052",
        "假冒檢警",
        "2026-09-12",
        "收到 LINE 傳來的「地檢署公文」　要求先匯「保證金」才能證明清白",
        ("AUTHORITY_CLAIM", "SAFE_ACCOUNT", "FIRST_BENEFICIARY", "URGENCY", "MULE_SIGNALS"),
        (
            "一名退休教師接到電話，對方自稱地檢署人員，說他涉及一起詐騙案，隨後用 LINE 傳來一張蓋有紅色印章的「公文」，上面寫著他的姓名和身分證號碼。",
            "對方表示，只要先匯一筆「保證金」到指定帳戶，證明資金來源清白，案子查清楚後就會全數退還。",
            "這位教師到銀行準備匯款 45 萬元，行員發現收款帳戶剛開戶不久，近幾天有多筆不同人匯入的記錄，便提醒他先查證。",
            "經 165 確認，真正的法院和地檢署不會用 LINE 傳公文，也不會要求民眾匯「保證金」。他當場取消了匯款。",
        ),
    ),
    NewsCase(
        "K-019",
        "假冒親友",
        "2026-08-05",
        "「阿嬤，是我啦，我換電話了」　假孫子借錢差點得手",
        ("FAMILY_EMERGENCY", "NEW_PHONE", "URGENCY", "FIRST_BENEFICIARY", "SECRECY_REQUEST"),
        (
            "一名阿嬤接到電話，對方一開口就說：「阿嬤，猜猜我是誰？」阿嬤順口叫出孫子的名字，對方就說自己換了新號碼，要她把舊號碼刪掉。",
            "隔天「孫子」又打來，說跟朋友做生意出了問題，急需 30 萬元周轉，還拜託阿嬤千萬不要跟他爸媽說。",
            "阿嬤到銀行匯款時，行員建議她先打孫子原本的電話問問看。電話接通後，孫子本人說他根本沒有換號碼，也沒有借錢。",
        ),
    ),
    NewsCase(
        "K-044",
        "假投資",
        "2026-07-21",
        "LINE 投資群「老師」保證獲利　退休族匯款前被提醒查證",
        ("ONLINE_ONLY", "HIGH_RETURN", "FIRST_BENEFICIARY", "LARGE_AMOUNT", "SECRECY_REQUEST"),
        (
            "一名退休族被拉進 LINE 投資群組，群組裡的「老師」每天分享股票明牌，群組成員也不斷貼出獲利截圖。",
            "「老師」私訊他，說有內部消息，保證一個月獲利三成，要他把錢匯到一個個人帳戶「加碼」，並提醒他不要告訴家人，以免「錯過機會」。",
            "他到銀行要匯 100 萬元，行員詢問後發現收款人是不認識的個人。行員提醒他，正規投資不會保證獲利，也不會要求匯到個人帳戶。他決定先回家和家人討論。",
        ),
    ),
    NewsCase(
        "K-063",
        "假投資",
        "2026-05-09",
        "「家裡浴室要加大」其實是匯給投資群　行員發現收款人是個人帳戶",
        ("COVER_STORY", "HIGH_RETURN", "FIRST_BENEFICIARY", "LARGE_AMOUNT", "PAYEE_MISMATCH"),
        (
            "一名七旬婦人到銀行要匯 120 萬元，說是家裡浴室要加大浴缸，還拿出一張裝修報價單。",
            "行員注意到報價單上沒有公司統編和地址，收款人也是個人帳戶，不是工程行，便關心問她是哪一家公司施工。",
            "婦人說不出來，後來才承認是投資群組的「老師」教她這樣說，說行員問的話就說是裝修。",
            "經行員陪同撥打 165 確認，這是假投資集團常用的「規避說詞」。婦人決定先不匯款。",
        ),
    ),
    NewsCase(
        "K-008",
        "假交友",
        "2026-06-14",
        "網路認識的「外國醫生」說包裹被海關扣　要求代付關稅",
        ("ONLINE_ONLY", "FIRST_BENEFICIARY", "URGENCY", "COVER_STORY"),
        (
            "一名婦人在網路上認識一位自稱在國外工作的「醫生」，兩人每天聊天好幾個月，但從來沒有見過面。",
            "對方說要寄一箱禮物給她，不久後卻有「海關人員」聯絡她，說包裹被扣住，要先付 15 萬元關稅才能領取。",
            "婦人到銀行匯款時，行員發現她說不清楚收款人是誰。經提醒後，她撥打 165 查證，才知道這是常見的假交友手法。",
        ),
    ),
)
CASE_BY_ID = {c.id: c for c in CASES}

# 有爬到的真實案例語料時（RAOZHA_AGENT_NEWS_PATH），相似案例改用檢索；沒有就用上面 7 則示範案例
CASE_INDEX = None  # raozha_agent.retrieval.CaseIndex；由 hub 啟動時設定
CONV_INDEX = None  # raozha_agent.conv_rag.ConvIndex（對話 RAG）；由 hub 啟動時設定


_COUNTS: dict = {}


def case_count(code: str) -> int:
    """案例庫裡有這個話術特徵的案例數（RAG 語料，沒有就用內建示範案例）。"""
    key = id(CASE_INDEX)
    if key not in _COUNTS:
        c: dict[str, int] = {}
        for d in CASE_INDEX.docs if CASE_INDEX else []:
            for p in d.patterns:
                c[p] = c.get(p, 0) + 1
        if not CASE_INDEX:
            for x in CASES:
                for p in x.p:
                    c[p] = c.get(p, 0) + 1
        _COUNTS.clear()
        _COUNTS[key] = c
    return _COUNTS[key].get(code, 0)


def case_for_customer(case_id: str) -> dict | None:
    if case_id in CASE_BY_ID:
        c = CASE_BY_ID[case_id]
        return {"id": c.id, "type": c.type, "title": c.title, "body": list(c.body), "src": NEWS_SRC}
    d = CASE_INDEX.get(case_id) if CASE_INDEX else None
    if d:
        return {
            "id": d.id,
            "type": d.scam_types[0],
            "title": d.title,
            "body": d.body_for_customer(),
            "src": d.credit(),
            "image": d.image,  # 虛構案例的插圖（沒有圖檔時前端會隱藏）
        }
    return None


COMPARE_ROWS = [
    ("打電話說您的帳戶涉及洗錢", "會寄紙本傳票，不會用電話辦案"),
    ("要您把錢匯到「監管帳戶」", "不會要民眾匯款或交錢"),
    ("叫您不要告訴家人", "不會要求您對家人保密"),
    ("說「銀行的人會說你被騙」", "銀行行員是在保護您的錢"),
]

OUTCOMES = {
    "withdrew": "交易已撤回（客戶決定）",
    "held": "交易暫緩（客戶回家與家人討論）",
    "escalated": "主管覆核後暫緩交易",
    "safe": "安全結案（交易背景合理）",
    "unresolved": "無法判定",
    "nc_done": "交易照常完成",
    "nc_hold": "交易暫緩",
    "nc_sup": "轉主管處理",
    "no_answer": "未接通／中途斷線（交易暫緩，待回撥）",
}
FOLLOWS = {
    "followup": ("schedule_followup", "3 天後由行員電話關懷"),
    "report": ("draft_police_report", "草擬警示帳戶通報"),
    "pattern": ("submit_case_pattern", "回饋案例庫"),
}
NOTE_CHIPS = {
    "客戶手機持續通話中": "ON_CALL",
    "客戶一直看手機上的指示": "ON_CALL",
    "客戶帶著寫好帳號的紙條": "NOTE_SCRIPT",
    "有人陪同但在門外等候": None,
}
DECLINE_REASONS = ["客戶已提供合理說明", "已知的固定往來對象", "客戶拒絕繼續對話", "其他（稍後補充）"]

# ---------------------------------------------------------------- 偵測


def mark(
    text: str, speaker: str, quotes: list[str] | None = None, analyzed: bool = False, tags: dict[str, str] | None = None
) -> str:
    """逐字稿標色。quotes：LLM 找到的證據原句（優先標）；analyzed：LLM 已經看過這句，就不再用規則標風險字（避免標到否定句）。"""
    out = html.escape(text)
    if speaker == "T":
        return re.sub(f"({BANNED})", r'<mark class="ban">\1</mark>', out)
    spans: list[tuple[int, int, str]] = []
    for raw in quotes or []:
        q = html.escape(raw)
        i = out.find(q)
        if q and i >= 0 and not any(s < i + len(q) and i < e for s, e, _ in spans):
            tag = (tags or {}).get(raw)
            spans.append((i, i + len(q), "risk ai" + (f'" data-tag="{html.escape(tag)}' if tag else "")))
    for cls, rx in (("good", _GOOD_RX),) if analyzed else (("risk", _RISK_RX), ("good", _GOOD_RX)):
        for m in re.finditer(rx, out):
            if m.end() > m.start() and not any(s < m.end() and m.start() < e for s, e, _ in spans):
                spans.append((m.start(), m.end(), cls))
    for s, e, cls in sorted(spans, reverse=True):
        out = f'{out[:s]}<mark class="{cls}">{out[s:e]}</mark>{out[e:]}'
    return out
