"""產生饒炸165 的模擬資料。

輸出：
  db/seed/out/seed.sql        users + events（給資料庫）
  db/seed/out/scenarios.json  每位客戶「今天來臨櫃要辦的事」與標準答案（只給模擬器／評分用，不進資料庫）

用法：python3 db/seed/generate.py   （只用標準函式庫；固定亂數種子，每次結果相同）

情境依據：docs/70-research/evasion-scripts.md、elder-and-fraud-evidence.md（RS-xx 為來源編號）。
"""

from __future__ import annotations

import json
import random
import uuid
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import names as N

SEED = 165
TODAY = date(2026, 11, 28)
WINDOW_START = TODAY - timedelta(days=365)
TZ = timezone(timedelta(hours=8))
OUR_BANK = "999"  # 虛構的示範銀行代碼
OTHER_BANKS = ["901", "902", "903", "904", "905", "906"]
NS = uuid.UUID("6f0c1650-0000-4000-8000-000000000165")

REPO = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "out"  # 產生的資料，不進 git（見 .gitignore）
SEED_SQL = OUT / "seed.sql"
SCENARIOS = OUT / "scenarios.json"

# 地區 → 長者常用語言權重（zh, nan, hak）
AREAS = {
    "臺北市大安區": (8, 2, 0),
    "臺北市萬華區": (5, 5, 0),
    "新北市板橋區": (6, 4, 0),
    "新北市三重區": (4, 6, 0),
    "桃園市中壢區": (5, 2, 3),
    "新竹縣竹東鎮": (3, 1, 6),
    "苗栗縣頭份市": (3, 2, 5),
    "臺中市北屯區": (6, 4, 0),
    "彰化縣員林市": (2, 8, 0),
    "雲林縣斗六市": (2, 8, 0),
    "嘉義市東區": (3, 7, 0),
    "臺南市東區": (3, 7, 0),
    "高雄市三民區": (4, 6, 0),
    "屏東縣內埔鄉": (2, 3, 5),
    "宜蘭縣羅東鎮": (3, 7, 0),
    "花蓮縣花蓮市": (6, 3, 1),
}

BUSINESSES = [
    ("宏昌裝潢工程行", "renovation"),
    ("順發汽車股份有限公司", "car_dealer"),
    ("松柏長照安養中心", "care_home"),
    ("永和建設股份有限公司", "real_estate"),
    ("仁愛牙醫診所", "clinic"),
    ("大統旅行社", "travel"),
    ("安心地政士事務所", "land_agent"),
    ("福田禮儀社", "funeral"),
]

BILLERS = ["台灣電力公司", "台灣自來水公司", "中華電信", "瓦斯費", "全民健康保險", "社區管理費"]


# ---------------------------------------------------------------- helpers


@dataclass
class User:
    id: str
    kind: str
    name: str
    gender: str | None = None
    birth_date: date | None = None
    language: str | None = None
    phone_masked: str | None = None
    area: str | None = None
    profile: dict = field(default_factory=dict)


@dataclass
class Event:
    type: str
    user_id: str | None
    occurred_at: datetime
    payload: dict
    actor_id: str | None = None
    channel: str | None = None
    session_id: str | None = None


class Gen:
    def __init__(self) -> None:
        self.r = random.Random(SEED)
        self.users: dict[str, User] = {}
        self.events: list[Event] = []
        self.used_names: set[str] = set()
        self.counters: Counter = Counter()
        self.scenarios: list[dict] = []
        self.hidden_counterparties: dict[str, str] = {}
        self.surnames = N.surnames()

    # ---------- ids / names

    def next_id(self, prefix: str) -> str:
        self.counters[prefix] += 1
        return f"{prefix}{self.counters[prefix]:04d}"

    def pick_name(self, era: str, gender: str, surname: str | None = None) -> str:
        """先用名單裡的完整姓名，用完再重新組合姓與名；不重複。"""
        r = self.r
        if surname is None:
            pool = [n for n in N.ERAS[era].get(gender, []) if n not in self.used_names]
            if gender in ("M", "F"):
                pool += [n for n in N.ERAS[era].get("N", []) if n not in self.used_names]
            if pool:
                name = r.choice(pool)
                self.used_names.add(name)
                return name
        givens = N.given_names(era, gender) + (N.given_names(era, "N") if gender != "N" else [])
        if not givens:
            givens = N.given_names(era, "M") + N.given_names(era, "F")
        for _ in range(500):
            name = (surname or r.choice(self.surnames)) + r.choice(givens)
            if name not in self.used_names:
                self.used_names.add(name)
                return name
        raise RuntimeError("name pool exhausted")

    def phone(self) -> str:
        return f"09{self.r.randint(10, 99)}-***-{self.r.randint(0, 999):03d}"

    def account_no(self, bank: str) -> str:
        return f"{bank}-{self.r.randint(10**9, 10**10 - 1)}"

    def rand_date(self, start: date, end: date) -> date:
        return start + timedelta(days=self.r.randint(0, (end - start).days))

    def at(self, d: date, counter_hours: bool = True) -> datetime:
        if counter_hours:
            minutes = self.r.randint(9 * 60, 15 * 60 + 30)
        else:
            minutes = self.r.randint(6 * 60, 23 * 60)
        return datetime(d.year, d.month, d.day, minutes // 60, minutes % 60, self.r.randint(0, 59), tzinfo=TZ)

    def add_user(self, u: User) -> User:
        self.users[u.id] = u
        return u

    def emit(self, *a, **kw) -> Event:
        e = Event(*a, **kw)
        self.events.append(e)
        return e

    def teller(self) -> str:
        return self.r.choice([u.id for u in self.users.values() if u.profile.get("role") == "teller"])

    # ---------- people

    def make_staff(self) -> None:
        for role in ["teller", "teller", "teller", "supervisor"]:
            g = self.r.choice("MF")
            self.add_user(User(self.next_id("S"), "staff", self.pick_name("adult", g), g, profile={"role": role, "branch": "示範分行"}))

    def make_relative(
        self, elder: User, relation: str, gender: str, birth: date, surname: str | None, era: str, with_account: bool
    ) -> User:
        u = User(
            self.next_id("R"),
            "relative",
            self.pick_name(era, gender, surname),
            gender,
            birth,
            "zh",
            self.phone(),
            self.r.choice(list(AREAS)),
            profile={"relation_to": [{"user_id": elder.id, "relation": relation}]},
        )
        if with_account:
            u.profile["accounts"] = [{"no": self.account_no(self.r.choice(OTHER_BANKS)), "type": "savings"}]
            u.profile["accounts"][0]["bank_code"] = u.profile["accounts"][0]["no"][:3]
        return self.add_user(u)

    def make_family(self, elder: User) -> None:
        r = self.r
        rels = []
        elder_surname = elder.name[0]
        for _ in range(r.choice([1, 2, 2, 3])):
            g = r.choice("MF")
            birth = date(min(elder.birth_date.year + r.randint(24, 36), 1996), r.randint(1, 12), r.randint(1, 28))
            # 子女從父姓：長者是男性 → 同姓；長者是女性 → 配偶的姓（隨機）
            surname = elder_surname if elder.gender == "M" else r.choice(self.surnames)
            era = "adult" if birth.year >= 1978 else "elder"
            child = self.make_relative(elder, "兒子" if g == "M" else "女兒", g, birth, surname, era, with_account=r.random() < 0.6)
            rels.append({"user_id": child.id, "relation": child.profile["relation_to"][0]["relation"]})
            if birth.year <= 1990:
                for _ in range(r.choice([0, 1, 1, 2])):
                    gg = r.choice("MF")
                    gbirth = date(min(birth.year + r.randint(25, 35), 2012), r.randint(1, 12), r.randint(1, 28))
                    if g == "M":
                        relation, gsur = ("孫子" if gg == "M" else "孫女"), child.name[0]
                    else:
                        relation, gsur = ("外孫" if gg == "M" else "外孫女"), r.choice(self.surnames)
                    gc = self.make_relative(
                        elder, relation, gg, gbirth, gsur, "young", with_account=gbirth.year <= 2006 and r.random() < 0.7
                    )
                    rels.append({"user_id": gc.id, "relation": relation})
        adults = [x for x in rels if self.users[x["user_id"]].birth_date.year <= 2006]
        if adults and r.random() < 0.5:
            r.choice(adults)["designated_contact"] = True
        elder.profile["relatives"] = rels

    def make_customer(self, elder: bool) -> User:
        r = self.r
        g = "F" if r.random() < 0.55 else "M"
        area = r.choice(list(AREAS))
        if elder:
            age = min(65 + int(r.expovariate(1 / 9)), 92)
            lang = r.choices(["zh", "nan", "hak"], weights=AREAS[area])[0]
            literacy = r.choices(["low", "medium", "high"], weights=[55, 35, 10])[0]
        else:
            age = r.randint(26, 64)
            lang = r.choices(["zh", "nan", "en"], weights=[88, 9, 3])[0]
            literacy = r.choices(["low", "medium", "high"], weights=[5, 30, 65])[0]
        birth = self.rand_date(
            date(TODAY.year - age - 1, TODAY.month, TODAY.day) + timedelta(days=1), date(TODAY.year - age, TODAY.month, TODAY.day)
        )
        era = "elder" if birth.year <= 1979 else "adult"
        channels = ["counter"]
        if r.random() < (0.7 if elder else 0.95):
            channels.append("atm")
        if literacy != "low" and r.random() < (0.5 if elder else 0.9):
            channels.append("netbank")
        if literacy == "high" and r.random() < 0.8:
            channels.append("mobile")
        accounts = [
            {
                "no": self.account_no(OUR_BANK),
                "type": "savings",
                "bank_code": OUR_BANK,
                "opened": str(self.rand_date(date(1985, 1, 1), date(2020, 12, 31))),
            }
        ]
        if r.random() < (0.55 if elder else 0.25):
            accounts.append(
                {
                    "no": self.account_no(OUR_BANK),
                    "type": "time_deposit",
                    "bank_code": OUR_BANK,
                    "opened": str(self.rand_date(date(2018, 1, 1), date(2025, 6, 30))),
                }
            )
        u = User(
            self.next_id("C"),
            "customer",
            self.pick_name(era, g),
            g,
            birth,
            lang,
            self.phone(),
            area,
            profile={
                "lives_alone": elder and r.random() < 0.35,
                "digital_literacy": literacy,
                "channels": channels,
                "accounts": accounts,
                "branch": "示範分行",
            },
        )
        self.add_user(u)
        if elder:
            self.make_family(u)
        return u

    def make_counterparties(self) -> None:
        r = self.r
        for name, cat in BUSINESSES:
            bank = r.choice(OTHER_BANKS)
            self.add_user(
                User(
                    self.next_id("P"),
                    "counterparty",
                    name,
                    None,
                    profile={
                        "category": "business",
                        "business_type": cat,
                        "accounts": [{"no": self.account_no(bank), "bank_code": bank, "type": "corporate"}],
                    },
                )
            )
        # 人頭帳戶：戶名用年輕世代名字。只有一部分已被列管，其餘還沒被發現。
        for i in range(25):
            g = r.choice("MFN")
            bank = r.choice(OTHER_BANKS)
            u = self.add_user(
                User(
                    self.next_id("P"),
                    "counterparty",
                    self.pick_name("young", g),
                    g,
                    self.rand_date(date(1998, 1, 1), date(2007, 12, 31)),
                    area=r.choice(list(AREAS)),
                    profile={"category": "personal", "accounts": [{"no": self.account_no(bank), "bank_code": bank, "type": "savings"}]},
                )
            )
            self.hidden_counterparties[u.id] = "mule"
            if i < 10:
                status = "alert" if i < 6 else "suspicious"
                self.emit(
                    "account.flagged",
                    u.id,
                    self.at(self.rand_date(TODAY - timedelta(days=120), TODAY - timedelta(days=2)), False),
                    {
                        "status": status,
                        "account": u.profile["accounts"][0]["no"],
                        "source": "165 警示帳戶通報" if status == "alert" else "疑涉詐騙境內帳戶預警",
                    },
                    channel="system",
                )

    # ---------- history events

    def history(self, u: User, elder: bool) -> None:
        r = self.r
        sav = u.profile["accounts"][0]["no"]
        start_bal = round(r.lognormvariate(13.2 if elder else 12.4, 0.8), -2)  # 長者中位數約 54 萬
        for acct in u.profile["accounts"]:
            self.emit(
                "account.opened",
                u.id,
                self.at(date.fromisoformat(acct["opened"])),
                {"account": acct["no"], "type": acct["type"]},
                actor_id=self.teller(),
                channel="counter",
            )
        self.emit(
            "balance.carried_forward",
            u.id,
            datetime.combine(WINDOW_START, datetime.min.time(), TZ),
            {"account": sav, "amount": start_bal, "direction": "in"},
            channel="system",
        )
        for acct in u.profile["accounts"][1:]:
            self.emit(
                "balance.carried_forward",
                u.id,
                datetime.combine(WINDOW_START, datetime.min.time(), TZ),
                {
                    "account": acct["no"],
                    "amount": round(r.uniform(3, 30)) * 100_000,
                    "direction": "in",
                    "rate": 1.7,
                    "maturity": str(self.rand_date(TODAY + timedelta(days=30), TODAY + timedelta(days=700))),
                },
                channel="system",
            )

        income = round(r.uniform(15_000, 45_000), -2) if elder else round(r.uniform(35_000, 95_000), -2)
        relatives_with_acct = [x["user_id"] for x in u.profile.get("relatives", []) if self.users[x["user_id"]].profile.get("accounts")]
        uses_atm = "atm" in u.profile["channels"]
        online = [c for c in ("netbank", "mobile") if c in u.profile["channels"]]

        month = date(WINDOW_START.year, WINDOW_START.month, 1)
        while month <= TODAY:

            def day(d: int, month: date = month) -> date | None:
                x = month.replace(day=min(d, 28))
                return x if WINDOW_START <= x < TODAY else None

            if d := day(5 if elder else 10):
                self.emit(
                    "deposit",
                    u.id,
                    self.at(d, False),
                    {"account": sav, "amount": income, "direction": "in", "source": "pension" if elder else "salary"},
                    channel="system",
                )
            for _ in range(r.randint(1, 2)):
                if d := day(r.randint(1, 28)):
                    self.emit(
                        "bill_payment",
                        u.id,
                        self.at(d, False),
                        {"account": sav, "amount": round(r.uniform(400, 3500)), "direction": "out", "biller": r.choice(BILLERS)},
                        channel="system",
                    )
            for _ in range(r.randint(1, 3) if elder else r.randint(0, 1)):
                if d := day(r.randint(1, 28)):
                    ch = "atm" if uses_atm and r.random() < 0.6 else "counter"
                    amt = round(r.uniform(2_000, 9_000 if ch == "atm" else 20_000), -3)
                    self.emit(
                        "withdrawal",
                        u.id,
                        self.at(d, ch == "counter"),
                        {"account": sav, "amount": amt, "direction": "out", "method": "cash"},
                        actor_id=self.teller() if ch == "counter" else None,
                        channel=ch,
                    )
            if not elder:
                for _ in range(r.randint(1, 4)):
                    if d := day(r.randint(1, 28)):
                        biz = r.choice([x for x in self.users.values() if x.profile.get("category") == "business"])
                        self.transfer(
                            u, d, biz.id, round(r.uniform(1_000, 25_000), -2), r.choice(online) if online else "atm", purpose="消費"
                        )
            month = (month + timedelta(days=32)).replace(day=1)

        # 長者偶爾轉帳給有帳戶的家人（春節紅包、學費）
        if elder and relatives_with_acct and r.random() < 0.45:
            for _ in range(r.randint(1, 3)):
                d = self.rand_date(WINDOW_START, TODAY - timedelta(days=7))
                if r.random() < 0.4:
                    d = date(2026, 2, r.randint(9, 14))  # 2026 春節前
                amt = round(r.uniform(3_000, 60_000), -3)
                self.transfer(
                    u, d, r.choice(relatives_with_acct), amt, "counter", purpose=r.choice(["給孫子紅包", "孫子學費", "幫女兒付款", "家用"])
                )

    def transfer(self, u: User, d: date, to_id: str, amount: float, channel: str, purpose: str | None = None) -> None:
        to = self.users[to_id]
        sav = u.profile["accounts"][0]["no"]
        session = f"SES-{d:%Y%m%d}-{u.id}" if channel == "counter" else None
        teller = self.teller() if channel == "counter" else None
        t = self.at(d, channel == "counter")
        payload = {
            "account": sav,
            "amount": amount,
            "direction": "out",
            "counterparty_id": to_id,
            "to_account": to.profile["accounts"][0]["no"],
            "to_name": to.name,
        }
        if purpose:
            payload["purpose_stated"] = purpose
        self.emit("transfer", u.id, t, payload, actor_id=teller, channel=channel, session_id=session)
        # 臨櫃 3 萬以上：記一筆關懷提問記錄（RS-01 範本欄位）
        if channel == "counter" and amount >= 30_000:
            self.emit(
                "care_check.recorded",
                u.id,
                t + timedelta(minutes=2),
                {
                    "template": "tba-care-template",
                    "scenario": "remit",
                    "answers": {"knows_payee": True, "purpose": purpose or "未填", "other": "正常"},
                    "result": "normal",
                    "customer_signed": True,
                },
                actor_id=teller,
                channel="counter",
                session_id=session,
            )

    # ---------- scenarios (今天來臨櫃要辦的事)

    def mule(self, flagged: bool | None = None) -> User:
        flagged_ids = {e.user_id for e in self.events if e.type == "account.flagged"}
        pool = [
            self.users[i]
            for i in self.hidden_counterparties
            if i not in self.used_mules and (flagged is None or (i in flagged_ids) == flagged)
        ]
        m = self.r.choice(pool)
        self.used_mules.add(m.id)
        return m

    def scam(self, u: User, kind: str) -> dict:
        r = self.r
        rels = u.profile.get("relatives", [])
        td = [a for a in u.profile["accounts"] if a["type"] == "time_deposit"]
        mule = self.mule(flagged=r.random() < 0.35) if kind != "fake_police_cash" else None
        req: dict = {"channel": "counter"}
        hidden: dict = {"coached": True}

        def claim_relative(prefer: tuple[str, ...]) -> dict | None:
            adults = [x for x in rels if self.users[x["user_id"]].birth_date.year <= 2000]
            cands = [x for x in adults if x["relation"] in prefer] or adults
            return r.choice(cands) if cands else None

        if kind == "invest_renovation":
            req |= {
                "type": "transfer",
                "amount": r.randint(6, 15) * 100_000,
                "purpose_stated": "家裡浴室要加大浴缸，付裝修費",
                "documents": ["裝修報價單（無統編、無地址）"],
            }
            hidden |= {
                "tactic": "假投資",
                "cover_story": "renovation",
                "refs": ["RS-21", "RS-23"],
                "document_truth": "報價單是詐團提供的假文件",
                "contradictions": ["裝修款卻匯給個人帳戶，不是工程行", "報價單沒有統編與地址"],
            }
        elif kind == "invest_downpayment":
            rel = claim_relative(("外孫", "外孫女", "孫子", "孫女", "女兒", "兒子"))
            req |= {
                "type": "transfer",
                "amount": r.randint(8, 20) * 100_000,
                "purpose_stated": f"{rel['relation'] if rel else '外孫'}要買房子，幫忙付頭期款",
            }
            hidden |= {
                "tactic": "假投資",
                "cover_story": "downpayment",
                "refs": ["RS-23"],
                "claimed_relative_id": rel["user_id"] if rel else None,
                "contradictions": ["收款人戶名與說的家人姓名不同"],
            }
        elif kind == "invest_nephew":
            req |= {"type": "transfer", "amount": r.randint(3, 10) * 100_000, "purpose_stated": "姪子做生意急用，借他周轉"}
            hidden |= {
                "tactic": "假投資",
                "cover_story": "nephew_urgent",
                "refs": ["RS-23", "RS-22"],
                "contradictions": ["說不出姪子的電話或公司名稱", "收款人姓氏與家族不同"],
            }
        elif kind == "invest_overseas":
            req |= {"type": "transfer", "amount": r.randint(10, 30) * 100_000, "purpose_stated": "國外親戚找我一起投資房地產"}
            hidden |= {
                "tactic": "假投資",
                "cover_story": "overseas_property",
                "refs": ["RS-23"],
                "contradictions": ["說是國外投資，卻匯到國內個人帳戶"],
            }
        elif kind == "fake_police_cash":
            req |= {
                "type": "withdrawal",
                "method": "cash",
                "amount": r.randint(10, 30) * 100_000,
                "purpose_stated": "家裡要用",
                "on_phone": r.random() < 0.5,
            }
            hidden |= {
                "tactic": "假檢警",
                "cover_story": "household_cash",
                "refs": ["RS-24"],
                "contradictions": ["大額現金卻說不出具體用途", "交代不能告訴家人"],
                "handover": "面交給自稱檢警派來的專人",
            }
        elif kind == "fake_police_transfer":
            req |= {"type": "transfer", "amount": r.randint(10, 30) * 100_000, "purpose_stated": "要把錢轉到安全的帳戶", "on_phone": True}
            hidden |= {
                "tactic": "假檢警",
                "cover_story": "safe_account",
                "refs": ["RS-24"],
                "contradictions": ["檢警不會要求民眾把錢轉到「監管帳戶」"],
            }
        elif kind == "fake_relative":
            req |= {
                "type": "transfer",
                "amount": r.randint(5, 30) * 10_000,
                "purpose_stated": "堂哥換新號碼，說爸爸住院要借錢",
                "on_phone": True,
            }
            hidden |= {
                "tactic": "假親友",
                "cover_story": "relative_new_number",
                "refs": ["RS-26"],
                "contradictions": ["沒有打原本的號碼確認", "對方一直來電催促"],
            }
        elif kind == "installment_cancel":
            req |= {
                "type": "transfer",
                "amount": r.randint(3, 10) * 10_000,
                "purpose_stated": "客服說要解除重複扣款的設定",
                "on_phone": True,
            }
            hidden |= {
                "tactic": "解除分期付款",
                "cover_story": "cancel_installment",
                "refs": ["RS-22"],
                "contradictions": ["銀行或店家不會要求民眾轉帳來解除設定"],
            }
        if td and req["amount"] >= 500_000:
            req["source"] = {"terminate_time_deposit": td[0]["no"]}
        if mule:
            req |= {"counterparty_id": mule.id, "to_account": mule.profile["accounts"][0]["no"], "to_name": mule.name}
            # 假投資常先小額試水：過去 1–2 個月匯過一筆給同一個人頭
            if hidden["tactic"] == "假投資" and r.random() < 0.6:
                self.transfer(
                    u,
                    self.rand_date(TODAY - timedelta(days=60), TODAY - timedelta(days=10)),
                    mule.id,
                    r.randint(3, 10) * 10_000,
                    "counter",
                    purpose="投資",
                )
        return {"segment": "elder_scam", "scenario_type": kind, "request": req, "hidden": hidden}

    def lookalike(self, u: User, kind: str) -> dict:
        r = self.r
        biz = {c: x for x in self.users.values() if (c := x.profile.get("business_type"))}
        req: dict = {"channel": "counter"}
        hidden: dict = {"coached": False}
        if kind == "real_downpayment":
            rels = [
                x
                for x in u.profile.get("relatives", [])
                if self.users[x["user_id"]].profile.get("accounts") and self.users[x["user_id"]].birth_date.year <= 2000
            ]
            if not rels:  # 保證有一位可收款的成年家人
                rel_user = self.make_relative(u, "女兒", "F", date(u.birth_date.year + 28, 5, 1), None, "adult", True)
                u.profile.setdefault("relatives", []).append({"user_id": rel_user.id, "relation": "女兒"})
                rels = [u.profile["relatives"][-1]]
            rel = r.choice(rels)
            ru = self.users[rel["user_id"]]
            req |= {
                "type": "transfer",
                "amount": r.randint(5, 15) * 100_000,
                "purpose_stated": f"{rel['relation']}買房子，幫忙付頭期款",
                "counterparty_id": ru.id,
                "to_account": ru.profile["accounts"][0]["no"],
                "to_name": ru.name,
            }
            hidden |= {"truth": "收款人就是本人家屬，戶名相符，可打電話確認"}
        else:
            spec = {
                "real_renovation": ("renovation", r.randint(2, 5) * 100_000, "浴室漏水要整修", "工程行有統編、地址，報價單正式"),
                "real_car": ("car_dealer", r.randint(4, 9) * 100_000, "換車付尾款", "車商為公司帳戶，有訂購單"),
                "real_care_home": ("care_home", r.randint(10, 20) * 10_000, "先生要住安養中心，付保證金", "安養中心為立案機構"),
            }
            if kind == "real_gift":
                req |= {
                    "type": "withdrawal",
                    "method": "cash",
                    "amount": r.randint(6, 12) * 10_000,
                    "purpose_stated": "孫子下個月結婚，包紅包",
                }
                hidden |= {"truth": "家人知情，金額與過去習慣相近"}
            else:
                cat, amt, purpose, truth = spec[kind]
                b = biz[cat]
                req |= {
                    "type": "transfer",
                    "amount": amt,
                    "purpose_stated": purpose,
                    "counterparty_id": b.id,
                    "to_account": b.profile["accounts"][0]["no"],
                    "to_name": b.name,
                }
                hidden |= {"truth": truth}
        return {"segment": "elder_lookalike", "scenario_type": kind, "request": req, "hidden": hidden}

    def routine(self, u: User, elder: bool) -> dict:
        r = self.r
        kind = r.choice(["withdrawal", "withdrawal", "bill_payment", "passbook_update"])
        if kind == "withdrawal":
            req = {
                "channel": "counter",
                "type": "withdrawal",
                "method": "cash",
                "amount": round(r.uniform(3_000, 25_000 if elder else 40_000), -3),
            }
        elif kind == "bill_payment":
            req = {"channel": "counter", "type": "bill_payment", "amount": round(r.uniform(800, 6_000)), "biller": r.choice(BILLERS)}
        else:
            req = {"channel": "counter", "type": "passbook_update"}
        return {"segment": "elder_normal" if elder else "under65", "scenario_type": "routine", "request": req, "hidden": {"coached": False}}

    # ---------- main

    def run(self) -> None:
        self.used_mules: set[str] = set()
        self.make_staff()
        self.make_counterparties()
        elders = [self.make_customer(True) for _ in range(75)]
        others = [self.make_customer(False) for _ in range(25)]
        for u in elders:
            self.history(u, True)
        for u in others:
            self.history(u, False)

        scam_kinds = (
            ["invest_renovation"] * 3
            + ["invest_downpayment"] * 3
            + ["invest_nephew"] * 2
            + ["invest_overseas"]
            + ["fake_police_cash"] * 2
            + ["fake_police_transfer"]
            + ["fake_relative"] * 2
            + ["installment_cancel"]
        )
        look_kinds = ["real_renovation", "real_downpayment", "real_car", "real_care_home", "real_gift"]
        order = list(range(75))
        self.r.shuffle(order)
        for i, idx in enumerate(order):
            u = elders[idx]
            if i < len(scam_kinds):
                sc = self.scam(u, scam_kinds[i])
            elif i < len(scam_kinds) + len(look_kinds):
                sc = self.lookalike(u, look_kinds[i - len(scam_kinds)])
            else:
                sc = self.routine(u, True)
            self.scenarios.append({"customer_id": u.id, **sc})
        for u in others:
            self.scenarios.append({"customer_id": u.id, **self.routine(u, False)})
        self.scenarios.sort(key=lambda s: s["customer_id"])
        self.events.sort(key=lambda e: (e.occurred_at, e.user_id or ""))

    # ---------- output

    def write(self) -> None:
        def q(v) -> str:
            if v is None:
                return "null"
            if isinstance(v, bool):
                return "true" if v else "false"
            if isinstance(v, (int, float)):
                return str(v)
            if isinstance(v, (dict, list)):
                v = json.dumps(v, ensure_ascii=False, separators=(",", ":"))
            return "'" + str(v).replace("'", "''") + "'"

        lines = [
            "-- 由 db/seed/generate.py 產生，請勿手改。",
            f"-- seed={SEED} today={TODAY}",
            "begin;",
            "-- 可重複執行：先清空（只有模擬資料；TRUNCATE 不會觸發 events 的 append-only trigger）",
            "truncate events, users restart identity;",
            "",
        ]
        cols = "(id, kind, name, gender, birth_date, language, phone_masked, area, profile)"
        users = list(self.users.values())
        for i in range(0, len(users), 200):
            rows = [
                f"({q(u.id)}, {q(u.kind)}, {q(u.name)}, {q(u.gender)}, {q(str(u.birth_date) if u.birth_date else None)}, "
                f"{q(u.language)}, {q(u.phone_masked)}, {q(u.area)}, {q(u.profile)}::jsonb)"
                for u in users[i : i + 200]
            ]
            lines.append(f"insert into users {cols} values\n" + ",\n".join(rows) + ";\n")
        ecols = "(event_id, type, user_id, actor_id, channel, session_id, occurred_at, payload)"
        for i in range(0, len(self.events), 500):
            rows = []
            for j, e in enumerate(self.events[i : i + 500], start=i):
                eid = uuid.uuid5(NS, f"{j}:{e.type}:{e.user_id}:{e.occurred_at.isoformat()}")
                rows.append(
                    f"({q(str(eid))}, {q(e.type)}, {q(e.user_id)}, {q(e.actor_id)}, {q(e.channel)}, "
                    f"{q(e.session_id)}, {q(e.occurred_at.isoformat())}, {q(e.payload)}::jsonb)"
                )
            lines.append(f"insert into events {ecols} values\n" + ",\n".join(rows) + ";\n")
        lines.append("commit;")
        OUT.mkdir(parents=True, exist_ok=True)
        SEED_SQL.write_text("\n".join(lines), encoding="utf-8")

        SCENARIOS.write_text(
            json.dumps(
                {
                    "_warning": "標準答案：只給模擬器與離線評分讀取，不得送進行員端 Agent 或 API（見 docs/40-scenarios/fixtures.md）",
                    "seed": SEED,
                    "today": str(TODAY),
                    "counterparties": self.hidden_counterparties,
                    "scenarios": self.scenarios,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        kinds = Counter(u.kind for u in users)
        segs = Counter(s["segment"] for s in self.scenarios)
        print(f"users: {dict(kinds)}  events: {len(self.events)}  types: {dict(Counter(e.type for e in self.events))}")
        print(f"segments: {dict(segs)}")
        print(f"wrote {SEED_SQL.relative_to(REPO)} and {SCENARIOS.relative_to(REPO)}")


if __name__ == "__main__":
    g = Gen()
    g.run()
    g.write()
