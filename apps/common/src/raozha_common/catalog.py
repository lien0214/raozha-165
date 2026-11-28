"""話術特徵與其他代碼的目錄（唯一正本）。

規則引擎、LLM 的 prompt、harness 的判斷、前端顯示都用這裡的代碼與說明。
特徵依據見 docs/70-research/evasion-scripts.md、bank-practices.md。
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Pattern:
    code: str
    label: str  # 給行員看的短說明
    source: str  # 交易｜帳戶查詢｜對話｜行員觀察
    definition: str = ""  # 給 LLM 的定義（只有「對話」類需要）
    examples: tuple[str, ...] = ()  # 符合的客戶說法
    not_examples: tuple[str, ...] = ()  # 容易誤判、但不算的說法
    propose: bool = False  # 一出現就提議開案


_P = [
    Pattern("FIRST_BENEFICIARY", "首次往來收款人", "交易"),
    Pattern("TD_TERMINATION", "提前解約定存", "交易"),
    Pattern("LARGE_AMOUNT", "金額異常偏高", "交易"),
    Pattern("MULE_SIGNALS", "收款帳戶已被列管", "帳戶查詢"),
    Pattern(
        "AUTHORITY_CLAIM",
        "自稱檢警／公務機關",
        "對話",
        "客戶轉述有人自稱檢察官、警察、法院、調查局、健保署、戶政等公務人員跟他聯絡，並跟這筆錢有關。",
        ("地檢署的檢察官打電話給我", "警察說我的帳戶被拿去洗錢", "健保局說我的卡被盜用，要轉給檢察官"),
        ("我兒子是警察", "上次去法院辦繼承"),
        True,
    ),
    Pattern(
        "SECRECY_REQUEST",
        "要求對家人保密",
        "對話",
        "客戶說有人要求他不要讓家人、行員或其他人知道這件事。",
        ("他說不能跟我兒子講", "偵查不公開，不能告訴別人", "他叫我不要讓銀行的人知道"),
        ("這是要給孫子的驚喜，先不要讓他知道",),
        True,
    ),
    Pattern(
        "SAFE_ACCOUNT",
        "「監管／安全帳戶」說法",
        "對話",
        "客戶提到要把錢轉到監管帳戶、安全帳戶、公證帳戶、保管帳戶，或要把錢先放到某個帳戶「保護」起來。",
        ("錢要先放到監管帳戶", "他說轉到安全帳戶，查完會還我", "法院要先保管我的錢"),
        (),
        True,
    ),
    Pattern(
        "COVER_STORY",
        "用途說法前後不一致",
        "對話",
        "客戶這次說的用途或收款人，跟前面說的不一樣，或說不出細節（例如說買房卻不知道房子在哪）。",
        ("（前面說買房）其實是要給朋友週轉", "就……買房子啦，在哪裡我也不太清楚"),
        (),
        False,
    ),
    Pattern(
        "PRE_WARNED",
        "被預告「銀行會說你被騙」",
        "對話",
        "客戶說有人事先告訴他，銀行行員會說他被騙、會阻擋他，叫他不要理會或照著教的話回答。",
        ("他說銀行的人一定會說我被騙", "他叫我說是要買房，不要理行員"),
        (),
        True,
    ),
    Pattern(
        "URGENCY",
        "催促當天完成",
        "對話",
        "客戶說今天一定要辦完、有時間限制，或不辦會有嚴重後果（凍結、被抓、錯過機會）。",
        ("今天三點前一定要匯", "不然我的帳戶會被凍結"),
        ("今天剛好有空就來辦",),
        False,
    ),
    Pattern(
        "CASH_HANDOVER",
        "要求領現金交給專人",
        "對話",
        "客戶說要把現金領出來交給某個人（專人、專員、司機、朋友的朋友）或放在指定地點。",
        ("等一下會有專人來跟我拿", "領出來放在信箱，他會派人來收"),
        ("領出來給孫子當學費",),
        True,
    ),
    Pattern(
        "FAMILY_EMERGENCY",
        "親友急需用錢",
        "對話",
        "客戶說親友出事、住院、車禍、被關、欠債，急著需要錢。",
        ("我孫子出車禍要賠錢", "姪子做生意週轉不過來"),
        (),
        False,
    ),
    Pattern(
        "NEW_PHONE",
        "對方換了新號碼",
        "對話",
        "客戶說要錢的親友最近換了新的電話號碼或 LINE。",
        ("他說他換新號碼了", "原本的 LINE 不能用，加了新的"),
        (),
        True,
    ),
    Pattern(
        "ONLINE_ONLY",
        "網路認識、未見過面",
        "對話",
        "收款的人或介紹投資的人，是在網路（LINE、臉書、交友軟體、遊戲）認識、沒有見過面。",
        ("我們在臉書認識的，還沒見過面", "LINE 群組的老師"),
        (),
        True,
    ),
    Pattern(
        "HIGH_RETURN",
        "保證高獲利",
        "對話",
        "客戶說投資保證獲利、穩賺不賠、報酬特別高，或有老師報明牌、內線消息。",
        ("老師說保證一個月賺兩成", "這是內線，穩賺的"),
        ("定存利率一點七",),
        True,
    ),
    Pattern(
        "PAYEE_MISMATCH",
        "收款人不是客戶說的人",
        "對話",
        "（由系統比對）客戶說錢是給某位家人，但收款帳戶的戶名不是這位家人。LLM 不需要判斷這一項。",
        propose=True,
    ),
    Pattern("ON_CALL", "辦理時持續通話／看手機指示", "行員觀察", propose=False),
    Pattern("NOTE_SCRIPT", "帶著寫好帳號的紙條", "行員觀察", propose=False),
]

PATTERNS: dict[str, Pattern] = {p.code: p for p in _P}
CONVERSATION_CODES = [p.code for p in _P if p.source == "對話" and p.code != "PAYEE_MISMATCH"]
TRIGGER_SRC = {"對話", "行員觀察"}
PROPOSE_ON = {p.code for p in _P if p.propose}

PURPOSES: dict[str, str] = {
    "housing": "買房",
    "renovation": "裝修",
    "invest": "投資",
    "loan": "借錢周轉",
    "family": "家用",
    "car": "買車",
    "safe_account": "監管帳戶",
    "customs": "關稅／運費",
    "medical": "醫療費",
    "other": "其他",
}
RELATIONS = [
    "外孫女",
    "外孫",
    "孫女",
    "孫子",
    "兒子",
    "女兒",
    "姪子",
    "姪女",
    "外甥",
    "堂哥",
    "表哥",
    "弟弟",
    "妹妹",
    "朋友",
    "同事",
    "老師",
]
FAMILY = {"外孫", "外孫女", "孫子", "孫女", "兒子", "女兒", "姪子", "姪女", "外甥"}
DECISIONS: dict[str, str] = {"withdraw": "今天不辦了", "hold": "先回家跟家人討論", "insist": "還是要辦"}
TELLER_ACTIONS: dict[str, str] = {
    "askPurpose": "問客戶這筆錢的用途",
    "askContact": "問對方怎麼聯絡客戶",
    "askPayee": "問收款帳戶是誰的名字",
    "invite165": "邀客戶打 165 確認",
    "callFamily": "請客戶直接打給家人確認",
}
BANNED_WORDS = ["詐騙", "被騙了", "騙子", "騙人"]


@dataclass(frozen=True)
class Catalog:
    """給 prompt 用的精簡版本。"""

    patterns: dict[str, Pattern] = field(default_factory=lambda: PATTERNS)

    def conversation_definitions(self) -> str:
        lines = []
        for c in CONVERSATION_CODES:
            p = PATTERNS[c]
            ex = "；".join(f"「{x}」" for x in p.examples)
            no = "；".join(f"「{x}」" for x in p.not_examples)
            lines.append(
                f"- {c}（{p.label}）：{p.definition}" + (f" 例：{ex}" if ex else "") + (f" 不算：{no}" if no else "")
            )
        return "\n".join(lines)
