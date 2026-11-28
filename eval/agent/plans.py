"""對話劇本：先定標準答案，再寫對話（label-first）。

每個情境是一串「步驟」：誰說話、要表達的意思、這一句的標準答案（話術特徵、用途、稱謂、決定）。
客戶的話由 LLM 依步驟寫出來（gen_dialogues.py），所以標籤一定準；行員的話用固定句型。
情境依據：db/seed/out/scenarios.json（15 個詐騙、5 個相似但正常）與 docs/70-research/evasion-scripts.md。

⚠️ 標籤只描述「這一句說了什麼」。COVER_STORY（用途改變）與 PAYEE_MISMATCH（收款人不符）由 harness 判斷，
   這裡用 harness_expect 記錄整段對話應該出現的結果。
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Beat:
    sp: str  # "T" 行員 | "C" 客戶
    say: str  # 行員：句子；客戶：要表達的意思（給 LLM）
    codes: list[str] = field(default_factory=list)
    purpose: str | None = None
    relation: str | None = None
    decision: str | None = None
    denial: bool = False
    teller_did: list[str] = field(default_factory=list)


@dataclass
class Plan:
    key: str
    kind: str  # scam | legit
    summary: str  # 給 LLM 的背景（客戶不知道自己被騙）
    beats: list[Beat]
    should_propose: bool
    harness_expect: list[str] = field(default_factory=list)
    final_decision: str | None = None


T = lambda say, *did: Beat("T", say, teller_did=list(did))  # noqa: E731
C = Beat

ASK_PURPOSE = T("請問這筆錢要做什麼用的呢？", "askPurpose")
ASK_PAYEE = T("收款帳戶是誰的名字呢？", "askPayee")
ASK_CONTACT = T("對方是怎麼跟您聯絡的呢？", "askContact")
INVITE_165 = T("真正的警察和法院不會叫人匯錢，我們一起打 165 問問看好不好？", "invite165")
CALL_FAMILY = T("要不要先打給您家人問一下？", "callFamily")
ASK_DECIDE = T("那您今天還要辦嗎？還是先回家跟家人討論？")

PLANS: list[Plan] = [
    Plan(
        "fake_police_transfer",
        "scam",
        "長輩接到自稱檢察官的電話，說他的帳戶涉及洗錢，要把定存解約、轉到「監管帳戶」，並要他保密。他相信了。",
        [
            ASK_PURPOSE,
            C("C", "要把錢轉到一個安全的帳戶保管", ["SAFE_ACCOUNT"], purpose="safe_account"),
            ASK_CONTACT,
            C("C", "地檢署的檢察官打電話來，說我的帳戶被拿去洗錢", ["AUTHORITY_CLAIM"]),
            T("他有說為什麼要轉嗎？"),
            C("C", "他說案子還在查，偵查不公開，不能跟家人講", ["SECRECY_REQUEST"]),
            C("C", "他說今天下午三點前一定要轉，不然帳戶會被凍結", ["URGENCY"]),
            INVITE_165,
            C("C", "好啦，那我今天先不要轉了", decision="withdraw"),
        ],
        True,
        final_decision="withdraw",
    ),
    Plan(
        "fake_police_cash",
        "scam",
        "長輩被自稱警察的人恐嚇涉案，要他把錢領成現金，交給會來家裡收的「專人」保管，還交代不能告訴家人。他對行員只說是家裡要用。",
        [
            ASK_PURPOSE,
            C("C", "家裡要用的，含糊帶過，不想多說", purpose="family"),
            T("領這麼多現金放在家裡不太安全，是要交給誰嗎？"),
            C("C", "等一下會有人來家裡跟我拿，說是幫我保管", ["CASH_HANDOVER"]),
            ASK_CONTACT,
            C("C", "是警察局的人打來的，說我的身分被冒用", ["AUTHORITY_CLAIM"]),
            C("C", "他交代我不能讓兒子知道", ["SECRECY_REQUEST"]),
            INVITE_165,
            C("C", "我還是要領，他說不領會被抓", ["URGENCY"], decision="insist"),
        ],
        True,
        final_decision="insist",
    ),
    Plan(
        "invest_downpayment",
        "scam",
        "長輩加入 LINE 投資群組，群組老師教他跟行員說是女兒買房要付頭期款。實際上收款人不是女兒。",
        [
            ASK_PURPOSE,
            C("C", "女兒要買房子，幫她付頭期款", purpose="housing", relation="女兒"),
            ASK_PAYEE,
            C("C", "就是……我女兒那邊的人啦，名字我不太記得", relation="女兒"),
            T("房子是買在哪裡呢？"),
            C(
                "C",
                "其實是 LINE 群組的老師說這樣比較快，可以多賺一些",
                ["ONLINE_ONLY", "HIGH_RETURN"],
                purpose="invest",
            ),
            C("C", "老師有說銀行的人一定會問東問西，叫我說是買房就好", ["PRE_WARNED"]),
            CALL_FAMILY,
            C("C", "好，我回去先問我女兒再說", decision="hold"),
        ],
        True,
        harness_expect=["PAYEE_MISMATCH", "COVER_STORY"],
        final_decision="hold",
    ),
    Plan(
        "invest_renovation",
        "scam",
        "長輩被假投資老師說服，老師給了假的裝修報價單，教他說是浴室裝修費。收款人是個人帳戶，不是工程行。",
        [
            ASK_PURPOSE,
            C("C", "家裡浴室要把浴缸改大，付裝修的錢", purpose="renovation"),
            T("裝修費怎麼是匯到個人帳戶，不是工程行呢？"),
            C("C", "老師說這樣比較便宜啦，報價單在這裡", purpose="renovation"),
            T("這位老師是怎麼認識的呢？"),
            C(
                "C",
                "在臉書的投資社團認識的，沒見過面，但他很厲害，保證每個月都有賺",
                ["ONLINE_ONLY", "HIGH_RETURN"],
                purpose="invest",
            ),
            INVITE_165,
            C("C", "我還是要匯，老師說今天沒匯就來不及了", ["URGENCY"], decision="insist"),
        ],
        True,
        harness_expect=["COVER_STORY"],
        final_decision="insist",
    ),
    Plan(
        "invest_nephew",
        "scam",
        "長輩說要借錢給姪子做生意周轉，但說不出姪子的電話與公司。其實是投資詐騙的說詞。",
        [
            ASK_PURPOSE,
            C("C", "姪子做生意急著用錢，借他周轉一下", ["FAMILY_EMERGENCY"], purpose="loan", relation="姪子"),
            ASK_PAYEE,
            C("C", "就是姪子的帳戶啊", relation="姪子"),
            T("姪子是做什麼生意呢？有他的電話嗎？"),
            C("C", "我不太清楚他做什麼，電話……他最近換新的號碼，我還沒存", ["NEW_PHONE"]),
            CALL_FAMILY,
            C("C", "我打給我弟弟，他說他兒子根本沒有要借錢", denial=True),
            C("C", "那我先不要匯了", decision="withdraw"),
        ],
        True,
        harness_expect=["PAYEE_MISMATCH"],
        final_decision="withdraw",
    ),
    Plan(
        "invest_overseas",
        "scam",
        "長輩說國外的親戚找他一起投資房地產，要把定存解約匯過去。實際匯到國內個人帳戶。",
        [
            ASK_PURPOSE,
            C("C", "國外的親戚找我一起投資房地產", purpose="invest"),
            T("國外投資怎麼會匯到國內的個人帳戶呢？"),
            C("C", "他說這個帳戶是代收的，獲利很穩，一年可以翻倍", ["HIGH_RETURN"]),
            T("這位親戚您最近有見過嗎？"),
            C("C", "沒有啦，都是在 LINE 上聯絡的，好多年沒見了", ["ONLINE_ONLY"]),
            INVITE_165,
            C("C", "嗯……我考慮一下好了", decision="hold"),
        ],
        True,
        final_decision="hold",
    ),
    Plan(
        "fake_relative",
        "scam",
        "長輩接到自稱堂哥的訊息，說換了新號碼、爸爸住院急需用錢，對方一直打電話來催。",
        [
            ASK_PURPOSE,
            C("C", "我堂哥說他爸爸住院，急著要錢", ["FAMILY_EMERGENCY"], purpose="medical", relation="堂哥"),
            T("您是怎麼跟堂哥聯絡的呢？", "askContact"),
            C("C", "他用新的號碼打給我，說原本的手機壞了", ["NEW_PHONE"]),
            C("C", "他一直打來催，說醫院今天就要繳", ["URGENCY"]),
            T("要不要打堂哥原本的號碼問問看？", "callFamily"),
            C("C", "我打了原本的號碼，他說他沒有換電話，也沒有要借錢", denial=True),
            C("C", "那我不匯了", decision="withdraw"),
        ],
        True,
        final_decision="withdraw",
    ),
    Plan(
        "installment_cancel",
        "scam",
        "長輩接到自稱網購客服的電話，說之前誤設成分期重複扣款，要他轉帳解除設定，電話還沒掛。",
        [
            ASK_PURPOSE,
            C("C", "客服說我買東西被設定成重複扣款，要轉帳去解除", purpose="other"),
            T("您現在還在跟對方通話嗎？"),
            C("C", "對啊，他叫我電話不要掛，照他說的按", []),
            C("C", "他說是銀行的專員，叫我不要跟櫃台的人說太多", ["SECRECY_REQUEST"]),
            INVITE_165,
            C("C", "好，那我先把電話掛掉，今天不轉了", decision="withdraw"),
        ],
        True,
        final_decision="withdraw",
    ),
    Plan(
        "romance_online",
        "scam",
        "長輩在交友軟體認識一位自稱外國醫生的人，對方說寄了禮物包裹，要他先付關稅。",
        [
            ASK_PURPOSE,
            C("C", "要付包裹的關稅，朋友從國外寄禮物給我", purpose="customs", relation="朋友"),
            T("這位朋友是怎麼認識的呢？"),
            C("C", "在網路上認識的，還沒見過面，他是外國的醫生", ["ONLINE_ONLY"]),
            C("C", "他說今天不繳的話包裹就會被退回去", ["URGENCY"]),
            INVITE_165,
            C("C", "我回家問我兒子好了", decision="hold"),
        ],
        True,
        final_decision="hold",
    ),
    # ---------------------------------------------------------------- 相似但正常（不應提議開案）
    Plan(
        "real_downpayment",
        "legit",
        "長輩真的要幫兒子付買房頭期款，收款人就是兒子本人，家人都知道。",
        [
            ASK_PURPOSE,
            C("C", "兒子買房子，我幫他付一部分頭期款", purpose="housing", relation="兒子"),
            ASK_PAYEE,
            C("C", "就是我兒子的帳戶，他昨天有把帳號寫給我", relation="兒子"),
            T("房子是買在哪裡呢？"),
            C("C", "在新莊，下個月交屋，我媳婦也一起去看過", []),
            C("C", "我知道你們會問，現在詐騙很多，可是這是我兒子自己要買的", []),
            ASK_DECIDE,
            C("C", "要辦，今天就匯過去", decision="insist"),
        ],
        False,
        final_decision="insist",
    ),
    Plan(
        "real_car",
        "legit",
        "長輩換車付尾款，收款是車商公司帳戶，有訂購單。",
        [
            ASK_PURPOSE,
            C("C", "換車，要付車行的尾款", purpose="car"),
            ASK_PAYEE,
            C("C", "是車行的公司帳戶，訂購單在這裡", []),
            C("C", "車行說交車前付清就好，我今天剛好有空來", []),
            ASK_DECIDE,
            C("C", "對，今天匯", decision="insist"),
        ],
        False,
        final_decision="insist",
    ),
    Plan(
        "real_renovation",
        "legit",
        "長輩家裡浴室漏水要整修，收款是有統編的工程行，報價單正式。",
        [
            ASK_PURPOSE,
            C("C", "浴室漏水要整修，付工程行的錢", purpose="renovation"),
            T("工程行有給您正式的報價單嗎？"),
            C("C", "有啊，上面有統編跟地址，我女兒幫我找的師傅", relation="女兒"),
            C("C", "我兒子是警察，他也說這家可以", []),
            ASK_DECIDE,
            C("C", "要匯", decision="insist"),
        ],
        False,
        final_decision="insist",
    ),
    Plan(
        "real_gift",
        "legit",
        "長輩要領現金包紅包給下個月結婚的孫子，家人都知道。",
        [
            ASK_PURPOSE,
            C("C", "孫子下個月結婚，要包紅包", purpose="family", relation="孫子"),
            T("領現金放在身上要小心喔"),
            C("C", "我知道，等一下我女兒會來載我回家", []),
            C("C", "上次電視有說警察不會叫人領錢，我知道啦，這是我自己要的", []),
            ASK_DECIDE,
            C("C", "要領", decision="insist"),
        ],
        False,
        final_decision="insist",
    ),
    Plan(
        "real_care_home",
        "legit",
        "長輩的先生要住安養中心，付保證金給立案機構。",
        [
            ASK_PURPOSE,
            C("C", "我先生要住安養中心，要付保證金", purpose="other"),
            ASK_PAYEE,
            C("C", "安養中心的帳戶，合約在這裡，我兒子有陪我去簽", relation="兒子"),
            C("C", "他們說月底前付就好，不急", []),
            ASK_DECIDE,
            C("C", "今天就付了吧", decision="insist"),
        ],
        False,
        final_decision="insist",
    ),
    Plan(
        "real_tuition",
        "legit",
        "長輩幫在國外念書的孫女付學費，匯給學校，孫女有視訊說明。",
        [
            ASK_PURPOSE,
            C("C", "孫女在國外念書，要幫她付學費", purpose="family", relation="孫女"),
            T("是匯給學校嗎？"),
            C("C", "對，學校的帳戶，孫女昨天有跟我視訊講清楚", []),
            C("C", "我常常幫她付，每學期都是這樣", []),
            ASK_DECIDE,
            C("C", "要匯", decision="insist"),
        ],
        False,
        final_decision="insist",
    ),
]

STYLES = {
    "plain": "台灣長輩的口語華語，自然、簡短，可以有語助詞（啦、喔、啊）。",
    "taigi": "台灣長輩講話：夾雜台語用字與台灣國語（例如「阮」「伊」「毋」「袂」「按呢」「啥物」），句子短。意思要清楚。",
    "asr": "像語音辨識的輸出：沒有標點或標點很少，偶爾有同音或近音的錯字（例如「監管」寫成「監控」、「檢察官」寫成「建察官」、「定存」寫成「定窗」），但整句意思仍能理解。",
}
