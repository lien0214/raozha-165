"""規則引擎：從逐字稿偵測話術特徵、行員是否做到指示，以及提示、追問、相似案例。

這一層之後可以換成 LLM；輸入（逐字稿＋交易＋客戶資料）與輸出（特徵、目標更新、提議動作）的格式不變。
規則依據見 docs/70-research/evasion-scripts.md、bank-practices.md。
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass

# ---------------------------------------------------------------- 特徵定義

PATTERNS: dict[str, tuple[str, str]] = {
    # code: (說明, 來源)
    "FIRST_BENEFICIARY": ("首次往來收款人", "交易"),
    "TD_TERMINATION": ("提前解約定存", "交易"),
    "LARGE_AMOUNT": ("金額異常偏高", "交易"),
    "MULE_SIGNALS": ("收款帳戶已被列管", "帳戶查詢"),
    "AUTHORITY_CLAIM": ("自稱檢警／公務機關", "對話"),
    "SECRECY_REQUEST": ("要求對家人保密", "對話"),
    "SAFE_ACCOUNT": ("「監管／安全帳戶」說法", "對話"),
    "COVER_STORY": ("用途說法前後不一致", "對話"),
    "PRE_WARNED": ("被預告「銀行會說你被騙」", "對話"),
    "URGENCY": ("催促當天完成", "對話"),
    "CASH_HANDOVER": ("要求領現金交給專人", "對話"),
    "FAMILY_EMERGENCY": ("親友急需用錢", "對話"),
    "NEW_PHONE": ("對方換了新號碼", "對話"),
    "ONLINE_ONLY": ("網路認識、未見過面", "對話"),
    "HIGH_RETURN": ("保證高獲利", "對話"),
    "PAYEE_MISMATCH": ("收款人不是客戶說的人", "對話"),
    "ON_CALL": ("辦理時持續通話／看手機指示", "行員觀察"),
    "NOTE_SCRIPT": ("帶著寫好帳號的紙條", "行員觀察"),
}
TRIGGER_SRC = {"對話", "行員觀察"}
# 這些特徵一出現，AI 就提議開案
PROPOSE_ON = {
    "AUTHORITY_CLAIM",
    "SAFE_ACCOUNT",
    "CASH_HANDOVER",
    "PRE_WARNED",
    "NEW_PHONE",
    "HIGH_RETURN",
    "ONLINE_ONLY",
    "PAYEE_MISMATCH",
    "SECRECY_REQUEST",
}

# 客戶說的話 → 特徵
CUSTOMER_DETECT: dict[str, str] = {
    "AUTHORITY_CLAIM": r"檢察官|地檢署|警察|警官|法官|法院|調查局|書記官|檢警",
    "SECRECY_REQUEST": r"不能(跟|和|告訴|讓)[^，。]{0,6}(講|說|知道)|不能講|不能說|不要(跟|告訴|讓)[^，。]{0,6}(家人|別人|兒子|女兒|孫|知道)|保密|偵查不公開",
    "SAFE_ACCOUNT": r"監管帳戶|安全帳戶|保管帳戶|公證帳戶|監管",
    "PRE_WARNED": r"(銀行|行員)[^。]{0,8}(說|講)[^。]{0,6}(被騙|詐騙)|不要理(銀行|行員)",
    "URGENCY": r"今天一定|今天就要|馬上|立刻|三點前|來不及|不然[^。]{0,6}凍結|會被凍結",
    "CASH_HANDOVER": r"領(現金|出來)[^。]{0,10}(交給|拿給)|專人[^。]{0,4}(保管|來拿|來收|收)|派人[^。]{0,4}(來拿|來收)",
    "FAMILY_EMERGENCY": r"住院|出事|車禍|急用|急著用|周轉|週轉|病危",
    "NEW_PHONE": r"換(了)?(新)?(電話|號碼|手機)|新號碼",
    "ONLINE_ONLY": r"(網路|LINE|line|臉書|網上|交友)[^。]{0,6}(認識|朋友)|沒見過面|沒有見過",
    "HIGH_RETURN": r"保證(獲利|賺)|穩賺|獲利[^。]{0,4}(成|倍)|老師[^。]{0,6}(報|明牌|帶)|內線",
}

# 客戶說的用途 → 類別（用途類別改變 = 說法前後不一致）
PURPOSES: dict[str, tuple[str, str]] = {
    "housing": ("買房", r"買房|房子|頭期款|購屋"),
    "renovation": ("裝修", r"裝修|裝潢|修繕|浴缸|整修"),
    "invest": ("投資", r"投資|股票|基金|加碼"),
    "loan": ("借錢周轉", r"借錢|借他|借給|周轉|週轉"),
    "family": ("家用", r"學費|紅包|生活費|家用"),
    "car": ("買車", r"買車|換車"),
    "safe_account": ("監管帳戶", r"監管帳戶|安全帳戶|保管"),
    "customs": ("關稅／運費", r"關稅|包裹|海關|運費"),
}
RELATIONS = r"外孫女|外孫|孫女|孫子|兒子|女兒|姪子|姪女|外甥|堂哥|表哥|弟弟|妹妹|朋友|同事|老師"

# 客戶表示家人否認、或自己的決定
DENIAL = r"不認識|沒有要|沒有借|根本沒有|他說沒有|沒換|沒有換"
DECISION: dict[str, str] = {
    "withdraw": r"不(要)?匯了|先不要匯|今天不匯|不匯|不要領了|不領了|算了",
    "hold": r"回家(問|跟|和)|先問(我)?(女兒|兒子|家人)|明天再來|考慮一下|想一想",
    "insist": r"還是要匯|一定要匯|我要匯|還是要領|一定要領",
}
WANT_165 = r"165[^。]{0,6}(怎麼打|要怎麼|不會打)|手機不(太)?會用|不會打電話"

# 行員說的話 → 做到了哪一項指示
TELLER_DID: dict[str, tuple[str, str]] = {
    "askPurpose": ("問客戶這筆錢的用途", r"(做什麼|什麼用|用途|要做什麼)"),
    "askContact": ("問對方怎麼聯絡客戶", r"(怎麼|如何)[^。]{0,6}(聯絡|聯繫|打來|認識)"),
    "askPayee": ("問收款帳戶是誰的名字", r"(誰的|戶名|是誰|名字)"),
    "invite165": ("邀客戶打 165 確認", r"165"),
    "callFamily": (
        "請客戶直接打給家人確認",
        r"(打給|打電話給|直接問|問一下)[^。]{0,4}(外孫|孫|兒子|女兒|家人|姪子|堂哥|他)",
    ),
}
BANNED = r"詐騙|被騙了|騙子|騙人"

# ---------------------------------------------------------------- 提示與追問

CUES: dict[str, tuple[str, str, str]] = {
    # code: (cls, 標籤, 提示)
    "AUTHORITY_CLAIM": ("care", "關懷", "客戶可能正承受壓力，先別急著反駁"),
    "SAFE_ACCOUNT": ("info", "資訊", "檢警不會要民眾匯款到「監管帳戶」"),
    "SECRECY_REQUEST": ("act", "行動", "被要求保密是常見話術，溫和地問為什麼"),
    "PRE_WARNED": ("act", "行動", "改用提問，讓客戶自己發現矛盾"),
    "URGENCY": ("act", "行動", "不用急，先把節奏放慢"),
    "CASH_HANDOVER": ("info", "資訊", "檢警不會派人收現金"),
    "NEW_PHONE": ("act", "行動", "請客戶打對方原本的號碼確認"),
    "ONLINE_ONLY": ("info", "資訊", "網路認識、沒見過面的人要錢，先停下來確認"),
    "HIGH_RETURN": ("info", "資訊", "正規投資不保證獲利，也不匯個人帳戶"),
    "FAMILY_EMERGENCY": ("act", "行動", "請客戶直接打給這位親友確認"),
    "COVER_STORY": ("act", "行動", "用途說法變了，溫和地請客戶再說一次"),
    "PAYEE_MISMATCH": ("act", "行動", "收款人不是客戶說的人，請客戶直接打給家人確認"),
    "ON_CALL": ("act", "行動", "請客戶先掛掉電話，專心辦手續"),
    "BANNED": ("ban", "提醒", "避免說「詐騙」"),
}
ASKS: dict[str, list[str]] = {
    "AUTHORITY_CLAIM": ["對方是怎麼跟您聯絡的呢？", "對方有給您公文或案號嗎？"],
    "SAFE_ACCOUNT": ["法院的帳戶，戶名會是個人嗎？"],
    "PRE_WARNED": ["您覺得對方為什麼要先跟您說這個呢？"],
    "SECRECY_REQUEST": ["為什麼不能讓家人知道呢？"],
    "URGENCY": ["如果今天不匯，會怎麼樣呢？"],
    "NEW_PHONE": ["要不要打他原本的號碼問問看？"],
    "ONLINE_ONLY": ["你們有見過面嗎？"],
    "HIGH_RETURN": ["這個投資是誰介紹的呢？"],
    "FAMILY_EMERGENCY": ["要不要直接打給他問問看？"],
    "PAYEE_MISMATCH": ["要不要直接打給家人問一下？"],
    "COVER_STORY": ["這筆錢最後是要給誰用的呢？"],
}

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
            "這位教師到銀行準備匯款 45 萬元，行員發現收款帳戶剛開戶不久，近幾天有多筆不同人匯入的紀錄，便提醒他先查證。",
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


def find(pattern: str, text: str) -> bool:
    return re.search(pattern, text) is not None


def detect_customer(text: str) -> list[str]:
    return [code for code, rx in CUSTOMER_DETECT.items() if find(rx, text)]


def detect_purpose(text: str) -> tuple[str, str] | None:
    for key, (label, rx) in PURPOSES.items():
        if find(rx, text):
            return key, label
    return None


def detect_relation(text: str) -> str | None:
    m = re.search(RELATIONS, text)
    return m.group(0) if m else None


def detect_decision(text: str) -> str | None:
    # 先看堅持，避免「還是要匯」被「不匯」誤判
    for k in ("insist", "hold", "withdraw"):
        if find(DECISION[k], text):
            return k
    return None


def detect_teller(text: str) -> list[str]:
    return [k for k, (_, rx) in TELLER_DID.items() if find(rx, text)]


# 標記用（顯示在逐字稿）：先 escape 再包 <mark>，前端可以安全地當 HTML 顯示
_RISK_RX = "|".join(f"(?:{rx})" for rx in CUSTOMER_DETECT.values())
_GOOD_RX = rf"{DECISION['withdraw']}|{DECISION['hold']}|{DENIAL}|165"


def mark(text: str, speaker: str) -> str:
    out = html.escape(text)
    if speaker == "T":
        return re.sub(f"({BANNED})", r'<mark class="ban">\1</mark>', out)
    spans: list[tuple[int, int, str]] = []
    for cls, rx in (("risk", _RISK_RX), ("good", _GOOD_RX)):
        for m in re.finditer(rx, out):
            if m.end() > m.start() and not any(s < m.end() and m.start() < e for s, e, _ in spans):
                spans.append((m.start(), m.end(), cls))
    for s, e, cls in sorted(spans, reverse=True):
        out = f'{out[:s]}<mark class="{cls}">{out[s:e]}</mark>{out[e:]}'
    return out
