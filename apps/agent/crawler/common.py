"""Shared helpers for the 饒炸165 fraud-news corpus crawler.

- Polite HTTP: generic User-Agent, robots.txt check, >=1s between requests per host,
  stops talking to a host after a 403/429.
- Store: append-only JSONL under data/news/, idempotent (skips URLs already stored).
- Tagging: keyword rules for scam_types / patterns / counter_intercept / elder
  (documented in data/news/README.md; keep the two in sync).
"""

from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.robotparser
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

import requests

REPO = Path(__file__).resolve().parents[3]
DATA = REPO / "data" / "news"
ARTICLES = DATA / "articles.jsonl"
IMAGES = DATA / "images.jsonl"
IMG_DIR = DATA / "images"
FAILURES = DATA / "failures.jsonl"

UA = "raozha165-research-crawler/0.1"
MIN_INTERVAL = 1.1  # seconds between requests to the same host

LICENSE_GOV = "TW-gov-website/OGDL-1.0"  # 政府網站資料開放宣告 → 政府資料開放授權條款第1版
LICENSE_NEWS = "copyrighted-news"


def sid(url: str) -> str:
    return hashlib.sha1(url.encode("utf-8")).hexdigest()[:12]


class HostBlocked(Exception):
    pass


@dataclass
class Http:
    session: requests.Session = field(default_factory=requests.Session)
    last: dict = field(default_factory=dict)
    blocked: set = field(default_factory=set)
    robots: dict = field(default_factory=dict)

    def __post_init__(self):
        self.session.headers.update({"User-Agent": UA, "Accept-Language": "zh-TW,zh;q=0.9"})

    def _wait(self, host: str):
        dt = time.time() - self.last.get(host, 0)
        if dt < MIN_INTERVAL:
            time.sleep(MIN_INTERVAL - dt)
        self.last[host] = time.time()

    def allowed(self, url: str) -> bool:
        p = urlparse(url)
        base = f"{p.scheme}://{p.netloc}"
        if base not in self.robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                self._wait(p.netloc)
                r = self.session.get(base + "/robots.txt", timeout=20)
                if r.status_code == 200 and "html" not in r.headers.get("content-type", ""):
                    rp.parse(r.text.splitlines())
                else:
                    rp.parse([])  # no robots → allow
            except requests.RequestException:
                rp.parse([])
            self.robots[base] = rp
        return self.robots[base].can_fetch(UA, url)

    def request(self, method: str, url: str, check_robots: bool = True, **kw) -> requests.Response:
        host = urlparse(url).netloc
        if host in self.blocked:
            raise HostBlocked(host)
        if check_robots and not self.allowed(url):
            raise PermissionError(f"robots.txt disallows {url}")
        self._wait(host)
        kw.setdefault("timeout", 30)
        r = self.session.request(method, url, **kw)
        if r.status_code in (403, 429):
            self.blocked.add(host)
            log_failure(host, url, f"HTTP {r.status_code}; host blocked for this run")
            raise HostBlocked(f"{host} {r.status_code}")
        r.raise_for_status()
        return r

    def get(self, url, **kw):
        return self.request("GET", url, **kw)

    def post(self, url, **kw):
        return self.request("POST", url, **kw)


def log_failure(source: str, url: str, reason: str):
    DATA.mkdir(parents=True, exist_ok=True)
    with FAILURES.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"source": source, "url": url, "reason": reason,
                            "at": time.strftime("%Y-%m-%dT%H:%M:%S")}, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- store

def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    # split on "\n" only: str.splitlines() would also break on U+2028 inside JSON strings
    return [json.loads(l) for l in path.read_text(encoding="utf-8").split("\n") if l.strip()]


class Store:
    def __init__(self):
        DATA.mkdir(parents=True, exist_ok=True)
        IMG_DIR.mkdir(parents=True, exist_ok=True)
        self.articles = {a["url"]: a for a in load_jsonl(ARTICLES)}
        self.images = {i["image_url"] + "|" + i["article_id"]: i for i in load_jsonl(IMAGES)}

    def has(self, url: str) -> bool:
        return url in self.articles

    def count(self, source: str) -> int:
        return sum(1 for a in self.articles.values() if a["source"] == source)

    def add_article(self, a: dict):
        if a["url"] in self.articles:
            return
        self.articles[a["url"]] = a
        with ARTICLES.open("a", encoding="utf-8") as f:
            f.write(json.dumps(a, ensure_ascii=False) + "\n")

    def add_image(self, http: Http, article_id: str, page_url: str, image_url: str, n: int,
                  alt: str, license: str, poster_ok: bool, data: bytes | None = None,
                  ext: str | None = None) -> str | None:
        key = image_url + "|" + article_id
        if key in self.images:
            return self.images[key]["id"]
        try:
            if data is None:
                r = http.get(image_url, check_robots=False)
                data = r.content
                ctype = r.headers.get("content-type", "")
            else:
                ctype = ""
        except Exception as e:  # noqa: BLE001
            log_failure("image", image_url, repr(e))
            return None
        if len(data) < 2000:  # tracking pixels / icons
            return None
        if not ext:
            ext = {"image/png": "png", "image/webp": "webp", "image/gif": "gif"}.get(ctype.split(";")[0], None)
            if not ext:
                m = re.search(r"\.(jpe?g|png|webp|gif)(?:$|\?)", image_url.lower())
                ext = m.group(1) if m else "jpg"
        iid = f"{article_id}_{n}"
        path = IMG_DIR / f"{iid}.{ext}"
        path.write_bytes(data)
        rec = {"id": iid, "article_id": article_id, "page_url": page_url,
               "image_url": image_url if not image_url.startswith("data:") else "(inline)",
               "local_path": str(path.relative_to(REPO)), "alt": alt[:200],
               "license": license, "poster_ok": poster_ok}
        self.images[key] = rec
        with IMAGES.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return iid


# ---------------------------------------------------------------- text utils

def clean(text: str) -> str:
    text = text.replace("　", " ").replace("\xa0", " ").replace("\r", "")
    text = text.replace(" ", "\n").replace(" ", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text)
    return text.strip()


def summarize(text: str, limit: int = 120) -> str:
    sents = re.split(r"(?<=[。！？!?])", text.replace("\n", ""))
    out = ""
    for s in sents:
        if len(out) + len(s) > limit:
            break
        out += s
    return (out or text[:limit]).strip()


# ---------------------------------------------------------------- tagging rules

SCAM_RULES = {
    "假冒檢警": r"假檢警|假冒.{0,6}(檢|警|公務|機構|官員|戶政|健保|金管會|法院)|自稱.{0,8}(檢察官|警官|警察|員警|法官|書記官|戶政|健保|公務|金管會|地檢|檢察署)|監管帳戶|安全帳戶|涉(嫌)?洗錢|偵查不公開|假公務員|假冒機構",
    "假冒親友": r"猜猜我是誰|假冒(親友|子女|兒子|女兒|孫|姪|胞?弟|兄|姊|妹|老友|朋友|親人|家人)|冒充.{0,3}(兒子|女兒|親友|孫|姪|弟|老友)|換(了)?(手機)?號碼|新號碼|自稱.{0,3}(兒子|女兒|孫子|姪子|弟弟|哥哥|老同學|老友)",
    "假投資": r"假投資|投資詐|投資群組|飆股|投資平[台臺]|明牌|診股|假冒.{0,4}(證券|投信|投顧)|保證獲利|穩賺|投顧|老師帶|股票群組|虛擬貨幣.{0,6}投資|投資.{0,6}虛擬貨幣|投資黃金|投資.{0,4}APP",
    "假交友": r"假交友|網戀|交友(軟體|網站|APP|平[台臺])|愛情詐|感情詐|網路交友|交往基金|未婚[妻夫]",
    "解除分期": r"解除分期|分期付款|重複扣款|誤設|設定錯誤.{0,6}(扣款|會員)|升級.{0,3}(VIP|會員)|取消.{0,4}(訂單|扣款).{0,10}(ATM|網銀)",
    "假網拍": r"假網拍|網拍|假賣家|一頁式|網購|拍賣|假買家|賣場|預購|假預付",
    "假中獎": r"中獎|抽獎|得獎通知",
    "假求職": r"求職|打工|徵才|家庭代工|兼職|假工作",
    "假貸款": r"貸款|借貸|代辦.{0,4}貸",
}

# 165dashboard FraudMethod/CaseTitle → scam_type
METHOD_MAP = [
    (r"機構|公務|檢警", "假冒檢警"),
    (r"親友|猜猜", "假冒親友"),
    (r"投資", "假投資"),
    (r"交友|愛情", "假交友"),
    (r"分期|交易異常|消費異常", "解除分期"),
    (r"網拍|購物|預付", "假網拍"),
    (r"中獎", "假中獎"),
    (r"求職|工作", "假求職"),
    (r"貸款", "假貸款"),
]

PATTERN_RULES = {
    "AUTHORITY_CLAIM": r"自稱.{0,8}(檢察官|警官|警察|員警|法官|書記官|戶政|健保|公務|金管會|地檢|檢察署|官員|局長|調查局|偵查)|假冒.{0,6}(檢|警|公務|機構|官員|戶政|健保|金管會|法院)|假檢警|偵查隊|假公務員|轉接.{0,6}(警察|警方|檢察)",
    "SECRECY_REQUEST": r"(不可|不能|不要|不得|別|勿|不准).{0,8}(告訴|跟|讓|透露|告知|聯絡).{0,6}(家人|親友|子女|任何人|別人|他人|兒子|女兒|配偶|太太|先生)|偵查不公開|保密",
    "SAFE_ACCOUNT": r"監管帳戶|安全帳戶|公證帳戶|資金(清查|監管)|監管.{0,6}(資金|存款|帳戶|金融卡)|(帳戶|資金).{0,4}監管",
    "COVER_STORY": r"謊稱|改口|說詞|支吾|說法.{0,4}(不一|反覆|矛盾|前後)|用途交代不清|交代不清|搪塞|(教|指導|要求).{0,10}(應付|回答|欺騙|騙).{0,6}(行員|銀行|警)|一下說.{0,20}一下(又)?說|藉口.{0,8}(裝潢|買車|買房|看病|植牙|還款|投資|借)",
    "PRE_WARNED": r"(行員|銀行|郵局|警察|警方).{0,10}(會|若|如果).{0,8}(說|詢問|問|勸).{0,10}(詐騙|被騙|你)|不要相信.{0,4}(行員|銀行|警)|(不要|別)聽.{0,4}(行員|銀行)|事先.{0,4}(教|告知|交代)|預告",
    "URGENCY": r"當天|今天(內|就)|立刻|馬上|盡快|儘快|急著|限時|催促|緊急|機會稍縱即逝|再不.{0,4}(買|匯|就)",
    "CASH_HANDOVER": r"面交|交給.{0,8}(專人|專員|收款|取款|指定|人員|車手|司機)|(領|提領|提取).{0,6}現金|現金.{0,6}(交付|交給|放置)|車手|取款|收水",
    "FAMILY_EMERGENCY": r"(兒子|女兒|孫子|孫女|姪子|親友|家人|弟弟|哥哥|老友|朋友|親戚).{0,12}(急需|急用|周轉|週轉|出事|車禍|被綁|住院|借錢|借款|缺錢)|猜猜我是誰|被綁架",
    "NEW_PHONE": r"換(了)?(新)?(手機)?號碼|新號碼|換(新)?手機|換(了)?LINE|新的LINE|重新加.{0,4}(LINE|好友)",
    "ONLINE_ONLY": r"網友|網路(上)?認識|交友(軟體|網站|APP|平[台臺])|(未曾|從未|沒有?)見(過)?面|網戀|(臉書|LINE|IG|Instagram|社群).{0,6}認識|認識.{0,4}網友",
    "HIGH_RETURN": r"保證獲利|穩賺|高獲利|高報酬|高利|獲利.{0,6}(倍|%|％|成)|飆股|保本|穩定獲利|翻倍|穩賺不賠",
    "TD_TERMINATION": r"定存|解約|解除定期|中途解約",
    "ON_CALL": r"(仍|還|持續|一直|不斷)(在)?(講電話|通話|聽電話|看手機)|通話中.{0,12}(臨櫃|行員|櫃[檯台]|提款|匯款|領款)|(臨櫃|櫃[檯台]|ATM|提款|匯款|領款).{0,15}(通話中|講電話|電話未掛|未掛斷|看手機)|電話遙控|遙控.{0,6}(提款|匯款|操作)|藍[芽牙]耳機|耳機|手機.{0,6}(指示|遙控)|視訊.{0,6}(指示|監控)",
    "NOTE_SCRIPT": r"紙條|字條|小抄|寫好.{0,8}(帳號|帳戶|說詞)|抄(寫)?.{0,4}(帳號|帳戶)|便條",
}

CN_NUM = {"一": 1, "二": 2, "兩": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


def _amount_wan(text: str) -> float:
    """Return the largest amount mentioned, in 萬元."""
    best = 0.0
    for m in re.finditer(r"(\d[\d,]*(?:\.\d+)?)\s*(萬|億)", text):
        try:
            v = float(m.group(1).replace(",", ""))
        except ValueError:
            continue
        best = max(best, v * (10000 if m.group(2) == "億" else 1))
    for m in re.finditer(r"([一二兩三四五六七八九]?十?[一二三四五六七八九]?)?(百|千)萬|([一二兩三四五六七八九十]+)億", text):
        if m.group(3):
            best = max(best, 10000)
        else:
            best = max(best, 100 if m.group(2) == "百" else 1000)
    return best


COUNTER_RE = re.compile(
    r"(行員|櫃員|櫃檯人員|櫃台人員|理專|銀行人員|郵局人員|郵務人員|金融機構人員|銀行員|襄理|經理|郵局|銀行|臨櫃).{0,40}"
    r"(攔阻|攔下|阻詐|阻止|察覺|發現有異|發覺有異|報警|通報|勸阻|關懷|識破|機警|起疑|覺得不對|察覺有異|關心)"
    r"|警銀聯手|警銀合作|警銀協力|臨櫃(攔阻|關懷|阻詐)|關懷提問"
)
COUNTER_ACTOR = re.compile(r"行員|櫃員|櫃檯|櫃台|臨櫃|理專|郵局|銀行人員|金融機構")
ELDER_RE = re.compile(
    r"長者|老翁|老婦|老嫗|阿嬤|阿媽|阿公|老人|長輩|銀髮|高齡|老太太|老先生|老伯|年邁|退休.{0,4}(老|長)|"
    r"(6[5-9]|[789]\d)\s*歲|[七八九]旬|[789]0多歲|[七八九]十多歲|[七八九]十餘歲"
)


def tag(title: str, text: str, hint_types: list[str] | None = None) -> dict:
    blob = f"{title}\n{text}"
    types = list(dict.fromkeys(hint_types or []))
    for t, rx in SCAM_RULES.items():
        if t not in types and re.search(rx, blob):
            types.append(t)
    if not types:
        types = ["其他"]
    pats = [p for p, rx in PATTERN_RULES.items() if re.search(rx, blob, re.I)]
    if _amount_wan(blob) >= 50:
        pats.append("LARGE_AMOUNT")
    counter = bool(COUNTER_RE.search(blob)) and bool(COUNTER_ACTOR.search(blob))
    elder = bool(ELDER_RE.search(blob))
    return {"scam_types": types, "patterns": pats, "counter_intercept": counter, "elder": elder}


def retag_all(store: "Store"):
    """Re-apply the (editable) keyword rules to every stored article and rewrite articles.jsonl."""
    for a in store.articles.values():
        hint = method_types(a.get("fraud_method") or "")
        a.update(tag(a["title"], a["text"], hint))
    tmp = ARTICLES.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        for a in store.articles.values():
            f.write(json.dumps(a, ensure_ascii=False) + "\n")
    tmp.replace(ARTICLES)
    # poster_ok only for images actually hosted by the official site (not fbcdn/ytimg/blog embeds)
    tmp = IMAGES.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        for i in store.images.values():
            host = urlparse(i["image_url"]).netloc if i["image_url"].startswith("http") else ""
            if i["poster_ok"] and host not in OFFICIAL_IMAGE_HOSTS:
                i["poster_ok"] = False
                i["license"] = "third-party image embedded in an official page; license unknown"
            f.write(json.dumps(i, ensure_ascii=False) + "\n")
    tmp.replace(IMAGES)


OFFICIAL_IMAGE_HOSTS = {"165.npa.gov.tw", "165dashboard.tw", "www.fsc.gov.tw"}


def method_types(method: str) -> list[str]:
    return [t for rx, t in METHOD_MAP if re.search(rx, method or "")]


def make_article(*, source: str, url: str, title: str, published_at: str | None, text: str,
                 license: str, redistribute: bool, hint_types=None, extra: dict | None = None) -> dict:
    text = clean(text)
    title = clean(title)
    a = {"id": sid(url), "source": source, "url": url, "title": title,
         "published_at": published_at, "text": text, "summary": summarize(text)}
    a.update(tag(title, text, hint_types))
    a.update({"images": [], "license": license, "redistribute": redistribute})
    if extra:
        a.update(extra)
    return a
