"""手機銀行轉帳的暫停規則（v1，決定性）。

符合任何一條 → 轉帳先暫停，建立待撥電話，由行員打給客戶走關懷提問（電話通路）。
每一條都寫明依據與出處，報告時能回答「為什麼是這條、這個門檻」。
不使用模型：沒有公開的交易層級資料，用模擬資料訓練只會學回我們自己寫的規則。

設計：docs/50-architecture/bank-app.md、cross-channel.md
"""

from __future__ import annotations

from dataclasses import dataclass

SRC_FSC_GREYLIST = (
    "https://www.banking.gov.tw/ch/home.jsp?id=540&parentpath=0%2C524%2C539"
    "&mcustomize=news_view.jsp&dataserno=202406200002&dtable=News"
)
SRC_MOI_STATS = "https://www.moi.gov.tw/News_Content.aspx?n=9&s=340735"
SRC_MOI_FAKE_POLICE = "https://www.moi.gov.tw/News_Content.aspx?n=4&s=330876"
SRC_DESIGN = "docs/50-architecture/cross-channel.md"
SRC_ON_CALL = "https://money.udn.com/money/story/5613/9781957"  # 國內銀行 App 通話中轉帳提醒（經濟日報）

MIN_AMOUNT = 30_000  # 沿用臨櫃關懷範本的 3 萬元
ELDER_AGE = 60  # 內政統計通報：60 歲以上被害人以投資詐欺最多


@dataclass(frozen=True)
class Rule:
    code: str
    label: str
    basis: str
    source: str


RULES: dict[str, Rule] = {
    r.code: r
    for r in [
        Rule(
            "COUNTER_HOLD",
            "72 小時內臨櫃關懷後主管暫緩",
            "臨櫃已由主管覆核暫緩的客戶，換通路再轉帳是常見手法；72 小時內任何對外轉帳都先電話確認"
            "（72 小時對齊結案後 3 天電話關懷）。",
            SRC_DESIGN,
        ),
        Rule(
            "COUNTER_WATCH",
            "72 小時內臨櫃關懷有疑點，轉給同一收款人或新收款人",
            "臨櫃撤回或暫緩的客戶，隔天改用網銀轉給同一個帳戶（或新的帳戶）是常見手法。",
            SRC_DESIGN,
        ),
        Rule(
            "PAYEE_LISTED",
            "收款帳戶已列警示或疑似人頭",
            "金管會「約定轉入帳號灰名單通報平台」：轉出行可即時查詢轉入帳號是否為警示、衍生管制帳戶；"
            "113 年 4 月上線首月關懷提問 6,170 筆，其中 1,196 筆客戶未續辦。",
            SRC_FSC_GREYLIST,
        ),
        Rule(
            "PAYEE_MANY",
            "同一個個人帳戶 7 天內有其他客戶轉入或要求轉入",
            "灰名單平台把「被約定次數」列為轉入帳號的風險資訊；人頭帳戶常在短時間內向多位被害人收款。"
            "公司行號帳戶不算。",
            SRC_FSC_GREYLIST,
        ),
        Rule(
            "ELDER_NEW_LARGE",
            f"{ELDER_AGE} 歲以上、首次往來、金額遠高於平常",
            "內政統計通報（115 年 1–6 月）：60 歲以上被害人以投資詐欺最多；"
            "刑事局 114 年上半年假檢警詐騙每案平均財損近 200 萬元。"
            f"金額門檻沿用臨櫃觸發：{MIN_AMOUNT:,} 元以上，且高於過去一年單筆最高與平常（P95）的 3 倍。",
            SRC_MOI_STATS,
        ),
        Rule(
            "PENDING_REVIEW",
            "已有一筆轉帳在等行員確認",
            "第一筆被暫停後，詐團常叫被害人換一個帳戶、換一個金額再轉一次。同一位客戶還有暫停中的轉帳時，"
            "後面的轉帳一律先暫停，等行員一起確認（E-27）。",
            SRC_DESIGN,
        ),
        Rule(
            "ON_CALL_TRANSFER",
            "轉帳時正在通話",
            "客戶操作手機銀行轉帳的當下，手機正在通話中：常見於詐團在電話上一步一步指示被害人操作。"
            "業者資料顯示，操作時正在通話在詐騙樣本中的比例約為正常交易的 30 倍（BioCatch，業者數據）；"
            "國內已有銀行 App 在通話中轉帳時提醒客戶。App 只回報「是否通話中」，不讀取通話對象或內容。",
            SRC_ON_CALL,
        ),
    ]
}


def evaluate(
    customer: dict, txn: dict, risk: dict | None, watch: dict | None, app: dict | None = None, pending: int = 0
) -> list[dict]:
    """回傳符合的規則（空 list = 放行）。txn 是 repo.assess 的結果；app 是手機銀行回報的操作訊號（選用）。"""
    hits: list[tuple[str, str]] = []
    if pending:  # 還有暫停中的轉帳（E-27）
        hits.append(("PENDING_REVIEW", f"還有 {pending} 筆暫停中的轉帳"))
    if app and app.get("on_call"):  # 其他操作訊號（貼上帳號、猶豫）只當佐證，不單獨暫停
        hits.append(("ON_CALL_TRANSFER", "App 回報：轉帳當下手機正在通話"))
    payee = txn.get("payee") or {}
    amount = float(txn["amount"])
    if risk and risk.get("level") == "hold":
        hits.append(("COUNTER_HOLD", f"標記來源 {risk.get('source_session')}"))
    elif risk and risk.get("level") == "watch":
        same = risk.get("payee_id") and risk["payee_id"] == payee.get("id")
        if same or (txn.get("first") and amount >= MIN_AMOUNT):
            hits.append(("COUNTER_WATCH", "同一收款人" if same else "新收款人、3 萬元以上"))
    if "MULE_SIGNALS" in txn.get("patterns", []):
        st = {"alert": "警示帳戶", "suspicious": "疑似人頭帳戶"}.get(payee.get("status"), payee.get("status"))
        hits.append(("PAYEE_LISTED", f"{payee.get('name')}：{st}"))
    others = [u for u in (watch or {}).get("customer_ids") or [] if u != customer["id"]]
    if others and payee.get("category") != "business":
        hits.append(("PAYEE_MANY", f"7 天內另有 {len(others)} 位客戶"))
    pats = txn.get("patterns", [])
    if (customer.get("age") or 0) >= ELDER_AGE and "FIRST_BENEFICIARY" in pats and "LARGE_AMOUNT" in pats:
        b = txn.get("baseline") or {}
        hits.append(("ELDER_NEW_LARGE", f"{customer.get('age')} 歲；過去一年單筆最高 NT$ {int(b.get('max') or 0):,}"))
    return [
        {"code": c, "label": RULES[c].label, "detail": d, "basis": RULES[c].basis, "source": RULES[c].source}
        for c, d in hits
    ]


CUSTOMER_MESSAGE = "這筆轉帳需要銀行跟您確認一下，行員會打電話給您。確認之前，錢不會轉出去。"


COACHED_CONFIRM_MS = 30_000  # 在確認頁停留超過 30 秒算「猶豫」


def app_signal_labels(app: dict | None) -> list[str]:
    """把 App 回報的操作訊號轉成給行員看的文字（C-12）。"""
    if not app:
        return []
    out = []
    if app.get("on_call"):
        out.append("轉帳時正在通話")
    if app.get("pasted_account"):
        out.append("收款帳號是貼上的")
    if (app.get("confirm_ms") or 0) >= COACHED_CONFIRM_MS:
        out.append(f"在確認頁停留 {int(app['confirm_ms'] // 1000)} 秒")
    if app.get("app_switches"):
        out.append(f"轉帳途中切換到其他 App {app['app_switches']} 次")
    return out


def app_patterns(app: dict | None) -> list[str]:
    """操作訊號 → 疑點特徵：通話中＝ON_CALL；貼上帳號又猶豫或切 App＝APP_COACHED。"""
    if not app:
        return []
    out = ["ON_CALL"] if app.get("on_call") else []
    hesitant = (app.get("confirm_ms") or 0) >= COACHED_CONFIRM_MS or (app.get("app_switches") or 0) > 0
    if app.get("pasted_account") and hesitant:
        out.append("APP_COACHED")
    return out
