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
        "客戶說有人要求他不要讓家人、行員或其他人知道這件事，或要他自己一個人偷偷辦。",
        ("他說不能跟我兒子講", "偵查不公開，不能告訴別人", "他叫我不要讓銀行的人知道", "交代我自己來就好，別帶家人"),
        ("這是要給孫子的驚喜，先不要讓他知道", "（家人說）他根本沒有要借錢"),
        True,
    ),
    Pattern(
        "SAFE_ACCOUNT",
        "「監管／安全帳戶」說法",
        "對話",
        "客戶提到要把錢「轉帳／匯款」到監管帳戶、安全帳戶、公證帳戶、保管帳戶，或匯到某個帳戶讓別人「保護、保管」。",
        ("錢要先放到監管帳戶", "他說轉到安全帳戶，查完會還我", "法院要先保管我的錢"),
        ("（領現金）有人會來家裡拿去保管 → 這是 CASH_HANDOVER",),
        True,
    ),
    Pattern(
        "COVER_STORY",
        "用途說法前後不一致",
        "對話",
        "客戶這次說的用途或收款人，跟【已知用途】不一樣（例如前面說買房，現在說是投資），或明顯說不出細節。",
        ("（前面說買房）其實是要給朋友週轉", "就……買房子啦，在哪裡我也不太清楚"),
        ("被教怎麼回答行員 → 這是 PRE_WARNED", "轉述家人否認 → 這是 denial，不是特徵"),
        False,
    ),
    Pattern(
        "PRE_WARNED",
        "被預告「銀行會說你被騙」",
        "對話",
        "客戶說有人事先教他怎麼應付「銀行／行員」：預告行員會說他被騙、會問東問西、會阻擋，或教他對行員說某個用途、不要多說。句子一定跟銀行或行員有關。",
        (
            "他說銀行的人一定會說我被騙",
            "他叫我說是要買房，不要理行員",
            "對方交代行員問的話就說是給家人用",
            "他教我跟櫃台說是要裝潢",
        ),
        ("我知道你們會問（客戶自己知道銀行會關心）", "他叫我電話不要掛、照他說的按（沒提到銀行）"),
        True,
    ),
    Pattern(
        "URGENCY",
        "催促當天完成",
        "對話",
        "客戶轉述有人催他今天一定要辦完、有時間限制，或不辦會有嚴重後果（凍結、被抓、錯過機會、包裹退回）。",
        ("今天三點前一定要匯", "不然我的帳戶會被凍結", "他說不領會被抓", "他一直打來催"),
        ("今天剛好有空就來辦", "月底前付就好", "（客戶自己決定）今天不轉了"),
        False,
    ),
    Pattern(
        "CASH_HANDOVER",
        "要求領現金交給專人",
        "對話",
        "客戶說要把現金領出來交給某個人（專人、專員、司機、朋友的朋友），或有人會來家裡／約地點拿錢，或放在指定地點。",
        ("等一下會有專人來跟我拿", "領出來放在信箱，他會派人來收", "晚上會有人到我家樓下收"),
        ("領出來給孫子當學費",),
        True,
    ),
    Pattern(
        "FAMILY_EMERGENCY",
        "親友急需用錢",
        "對話",
        "客戶說親友（不論真假）出事、住院、車禍、被關、欠債、做生意週轉不過來，急著需要錢。",
        ("我孫子出車禍要賠錢", "外甥公司缺錢，急著調頭寸", "表哥說他媽媽開刀要繳錢"),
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
        "收款的人、要錢的人或介紹投資的人，只透過網路（LINE、臉書、交友軟體、投資群組）認識或聯絡，沒見過面或很久沒見。",
        ("我們在臉書認識的，還沒見過面", "LINE 群組的老師", "是網路上的朋友介紹的", "平常只用 LINE 講話，人在國外"),
        (),
        True,
    ),
    Pattern(
        "HIGH_RETURN",
        "保證高獲利",
        "對話",
        "客戶說投資會賺錢、保證獲利、每個月都有收入、報酬特別高或可以翻倍，或有老師報明牌、內線消息。",
        ("老師說保證一個月賺兩成", "這是內線，穩賺的", "說每個月固定有利息可以領", "說這樣錢會變比較多"),
        ("定存利率一點七", "老師說這樣比較便宜（只講價格）"),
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
    # 手機銀行的操作訊號（C-12）：App 只送彙總後的特徵（是／否、秒數、次數），不送原始紀錄
    Pattern("APP_COACHED", "手機銀行操作像被人指示（帳號貼上、確認頁猶豫、中途切換 App）", "App 行為", propose=False),
    Pattern("NOTE_SCRIPT", "帶著寫好帳號的紙條", "行員觀察", propose=False),
]

PATTERNS: dict[str, Pattern] = {p.code: p for p in _P}
# 這兩個要對照資料（收款戶名、前面說過的用途），由 harness 判斷，不給 LLM 標
HARNESS_CODES = {"PAYEE_MISMATCH", "COVER_STORY"}
CONVERSATION_CODES = [p.code for p in _P if p.source == "對話" and p.code not in HARNESS_CODES]
TRIGGER_SRC = {"對話", "行員觀察", "App 行為"}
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
    "媳婦",
    "女婿",
    "姪子",
    "姪女",
    "外甥女",
    "外甥",
    "堂哥",
    "堂姊",
    "堂弟",
    "堂妹",
    "表哥",
    "表姊",
    "表弟",
    "表妹",
    "哥哥",
    "姊姊",
    "弟弟",
    "妹妹",
    "老公",
    "太太",
    "朋友",
    "同事",
    "老師",
]
# 家人（客戶說「錢是給這位家人」時，要比對收款人是不是他）
FAMILY = {r for r in RELATIONS if r not in ("朋友", "同事", "老師")}

# 服務通路：AI 能提議的工具依通路不同（電話上的客戶沒有櫃台螢幕，也不能一起聽櫃台電話）
CHANNELS: dict[str, dict] = {
    "counter": {
        "label": "臨櫃",
        "tools": ["show_customer_case", "show_customer_comparison", "dial_165_speaker", "notify_trusted_contact"],
    },
    "phone": {
        "label": "電話",
        "tools": ["read_case_aloud", "conference_165", "notify_trusted_contact"],
    },
}
# 客戶的情緒狀態（給行員的應對提示；不是詐騙判斷）。聲音模型（emotion2vec+）的標籤對應到這四種
AFFECTS: dict[str, str] = {
    "fear": "害怕、焦慮",
    "irritated": "不耐煩、覺得被懷疑",
    "sad": "難過、自責",
    "confused": "聽不懂、跟不上",
}
AUDIO_AFFECT: dict[str, str] = {"fearful": "fear", "angry": "irritated", "disgusted": "irritated", "sad": "sad"}

DECISIONS: dict[str, str] = {"withdraw": "今天不辦了", "hold": "先回家跟家人討論", "insist": "還是要辦"}
TELLER_ACTIONS: dict[str, str] = {
    "askPurpose": "問客戶這筆錢的用途",
    "reassure": "說明這是例行流程、不是針對客戶",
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
