"""相似案例檢索（RAG 的 R）：從真實的 165 案例與新聞裡，找跟眼前這段對話最像的。

語料：data/news/articles.jsonl（apps/agent/crawler 產生，不進 git）；沒有的話用內建的虛構案例庫
     cases/fictional-cases.jsonl（S-13：依 165 公開手法撰寫、可自由使用，AWS 與簡報都用這份）。
方法：BM25（中文雙字切詞，不需要額外套件）＋ 話術特徵重疊加權 ＋ 臨櫃攔阻／長輩案例加權。
     搜尋引擎就能取代向量資料庫——重點不是檢索技術，而是「用什麼查、查到怎麼用」。

版權：新聞（redistribute=false）只給客戶看標題與短摘要並標出處；165 官方內容照原文、不改寫（165 宣導素材的使用條件）。
"""

from __future__ import annotations

import json
import math
import os
import re
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache

from raozha_common.catalog import PATTERNS

# 適合給長輩看的「案例」來源；常見問答、下載專區、圖卡這類不當案例用
CASE_SOURCES = ("詐騙案例", "縣市案例摘要", "最新消息", "中央社", "公視", "金管會", "虛構示範案例")
FICTIONAL = os.path.join(os.path.dirname(__file__), "cases", "fictional-cases.jsonl")
_CJK = re.compile(r"[一-鿿]+|[A-Za-z0-9]+")


def tokens(text: str) -> list[str]:
    out: list[str] = []
    for m in _CJK.finditer(text or ""):
        w = m.group(0)
        if w.isascii():
            out.append(w.lower())
        else:
            out += [w[i : i + 2] for i in range(len(w) - 1)] or [w]
    return out


@dataclass
class Doc:
    id: str
    title: str
    source: str
    date: str
    url: str
    summary: str
    text: str
    patterns: list[str]
    scam_types: list[str]
    counter_intercept: bool
    elder: bool
    redistribute: bool
    poster_images: list[str] = field(default_factory=list)
    image: str = ""  # 虛構案例的插圖（apps/web/public/cases/<id>.png；用 image_prompt 生成）

    def body_for_customer(self, max_paras: int = 4, max_chars: int = 110) -> list[str]:
        """客戶螢幕：官方內容照原文前幾段（太長就截斷、不改寫）；新聞只用摘要。"""
        if not self.redistribute and not self.source.startswith(("165", "金管會", "虛構")):
            return [self.summary]
        paras = [p.strip() for p in self.text.split("\n") if len(p.strip()) > 8]
        return [p if len(p) <= max_chars else p[:max_chars] + "……" for p in paras[:max_paras]] or [self.summary]

    def credit(self) -> str:
        if self.source == "虛構示範案例":
            return "虛構示範案例・依 165 公開宣導手法撰寫，非真實事件"
        kind = "新聞摘要" if not self.source.startswith(("165", "金管會")) else "官方案例"
        return f"{kind}・來源：{self.source}" + (f"（{self.date}）" if self.date else "")


class CaseIndex:
    def __init__(self, docs: list[Doc], k1: float = 1.4, b: float = 0.75):
        self.docs = docs
        self.by_id = {d.id: d for d in docs}
        self.k1, self.b = k1, b
        self.tf: list[Counter] = []
        df: Counter = Counter()
        for d in docs:
            toks = tokens(d.title) * 2 + tokens(d.summary) + tokens(d.text[:1500])
            c = Counter(toks)
            self.tf.append(c)
            df.update(c.keys())
        self.len = [sum(c.values()) for c in self.tf]
        self.avg = sum(self.len) / max(1, len(self.len))
        n = len(docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    @classmethod
    def load(cls, path: str) -> CaseIndex | None:
        """有新聞語料就用新聞；沒有（或路徑不存在）就用內建的虛構案例庫。"""
        if not path or not os.path.exists(path):
            path = FICTIONAL
        if not os.path.exists(path):
            return None
        docs = read_docs(path)
        return cls(docs) if docs else None

    def _bm25(self, q: list[str], i: int) -> float:
        tf, dl, s = self.tf[i], self.len[i], 0.0
        for t in set(q):
            f = tf.get(t)
            if f:
                s += self.idf.get(t, 0) * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / self.avg))
        return s

    def _base(self, query: str, q: list[str]) -> list[float]:
        """每篇的文字相關度（0–1）。預設 BM25；RAG 版（rag.RagIndex）改成 BM25＋向量的 RRF 融合。"""
        raw = [self._bm25(q, i) for i in range(len(self.docs))]
        top = max(raw, default=0) or 1.0
        return [x / top for x in raw]

    def search(self, query: str, patterns: tuple[str, ...] | list[str], k: int = 3) -> list[dict]:
        return list(self._search(query, tuple(sorted(patterns)), k))

    @lru_cache(maxsize=256)  # noqa: B019 — 索引建好就不變，快取查詢結果
    def _search(self, query: str, patterns: tuple[str, ...], k: int) -> tuple[dict, ...]:
        q = tokens(query) + [t for p in patterns for t in tokens(PATTERNS[p].label)]
        conv = {p for p in patterns if PATTERNS[p].source in ("對話", "行員觀察")}
        base = self._base(query, q)
        scored = []
        for i, s in enumerate(base):
            d = self.docs[i]
            hit = [p for p in patterns if p in d.patterns]
            if conv and not (set(hit) & conv):  # 至少要有一個對話特徵重疊，行員才說得出「哪裡像」
                continue
            score = s + 0.8 * len(hit) / max(1, len(patterns)) + 0.25 * d.counter_intercept + 0.15 * d.elder
            scored.append((score, i, hit))
        scored.sort(key=lambda x: -x[0])
        return tuple(self._out(score, i, hit) for score, i, hit in scored[:k])

    def _out(self, score: float, i: int, hit: list[str]) -> dict:
        d = self.docs[i]
        return {
            "id": d.id,
            "type": d.scam_types[0],
            "date": d.date,
            "title": d.title,
            "body": d.body_for_customer(),
            "src": d.credit(),
            "url": d.url,
            "hit": hit,
            "total": len(d.patterns),
            "score": round(score, 3),
            "counter_intercept": d.counter_intercept,
            "image": d.image,
        }

    def get(self, doc_id: str) -> Doc | None:
        return self.by_id.get(doc_id)


def read_docs(path: str) -> list[Doc]:
    """讀語料（jsonl）：只留適合給長輩看的案例來源，太短的不要。"""
    docs = []
    for line in open(path, encoding="utf-8"):
        a = json.loads(line)
        if not any(s in a.get("source", "") for s in CASE_SOURCES) or len(a.get("text", "")) < 60:
            continue
        docs.append(
            Doc(
                id=a["id"],
                title=a["title"],
                source=a["source"],
                date=(a.get("published_at") or "")[:10],
                url=a["url"],
                summary=a.get("summary") or a["text"][:120],
                text=a["text"],
                patterns=[p for p in a.get("patterns", []) if p in PATTERNS],
                scam_types=a.get("scam_types") or ["其他"],
                counter_intercept=bool(a.get("counter_intercept")),
                elder=bool(a.get("elder")),
                redistribute=bool(a.get("redistribute")),
                poster_images=a.get("images", []),
                image=f"/cases/{a['id']}.png" if a.get("source") == "虛構示範案例" else "",
            )
        )
    return docs
