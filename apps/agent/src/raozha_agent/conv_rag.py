"""對話 RAG：客戶每說一句，找過去示範對話裡「最像的那一刻」，給行員參考那時接著怎麼問、最後結果如何。

單位 = 一來一往（行員前一句＋客戶這句），存在 conv_turns（db/migrations/0006_conv_turns.sql）。
語料 = data/agent-eval 的模擬對話（LLM 依 165 公開案例寫的，不是真實錄音；畫面上稱「類似對話」）。

檢索 = 三個排名做加權 RRF：
  dense  bge-m3 cosine（換說法、口語、ASR 錯字都找得到）   w=1.0
  bm25   中文雙字切詞（關鍵字：監管帳戶、LINE、保證金）       w=1.0
  codes  SOP 引擎偵測到的話術特徵 vs 那一刻的標註           w=0.5
RRF 只看名次，不必把 BM25（無上限）和 cosine（0–1）調成同一尺度；但 RRF 一定排得出第一名，
所以另外用 cosine 門檻（MIN_COS）決定要不要顯示。同一個案例（family，含不同說法）只取最像的一刻。
權重與門檻：eval/rag/conv_eval.py 的結果（docs/50-architecture/rag.md）。

    python -m raozha_agent.conv_rag ingest ../../data/agent-eval/dataset.v2.jsonl ../../data/agent-eval/dialogues.jsonl
    python -m raozha_agent.conv_rag search "行員：錢要做什麼用？ 客戶：要轉去監管帳戶保管" SAFE_ACCOUNT
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import os
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from functools import lru_cache

from raozha_common.config import link

from .rag import Embedder, _vec
from .retrieval import tokens

log = logging.getLogger("raozha.conv_rag")
RRF_K = 60
WEIGHTS = {"dense": 1.0, "bm25": 1.0, "codes": 0.5}
MIN_COS = 0.7  # 低於這個不顯示。同領域的句子 bge-m3 cosine 都偏高（多在 0.75 以上），門檻只擋掉離題的話
# dialogues.jsonl 的劇本 → 跟 dataset.v2 一樣的詐騙類別
PLAN_GROUP = {
    "fake_police_transfer": "假冒檢警",
    "fake_police_cash": "假冒檢警",
    "invest_downpayment": "假投資",
    "invest_renovation": "假投資",
    "invest_nephew": "假投資",
    "invest_overseas": "假投資",
    "fake_relative": "假冒親友",
    "installment_cancel": "解除分期",
    "romance_online": "假交友",
}
SHORT = re.compile(
    r"^[\s，。！？、…~～]*(對|好|嗯|是|喔|哦|啊|呃|沒有|不是|不要|知道|好啦|對啊|是啊|嗯嗯|沒事)?[\s，。！？、…~～啦呀耶喔]*$"
)


@dataclass
class Turn:
    id: str
    dialogue_id: str
    family: str
    source: str
    split: str
    scam_group: str
    title: str
    turn_no: int
    teller_q: str
    customer: str
    codes: list[str] = field(default_factory=list)
    next_q: str = ""
    next_did: list[str] = field(default_factory=list)
    outcome: str = ""

    @property
    def text(self) -> str:
        return context_text(self.teller_q, self.customer)


def context_text(teller_q: str, customer: str) -> str:
    return (f"行員：{teller_q}\n" if teller_q else "") + f"客戶：{customer}"


def is_backchannel(customer: str) -> bool:
    """「對」「好」「嗯」這種太短的回話：不查，沿用上一次結果。"""
    return len(re.sub(r"[\s，。！？、…]", "", customer)) < 4 or bool(SHORT.match(customer))


def read_dialogues(path: str) -> list[Turn]:
    src = os.path.basename(path).removesuffix(".jsonl")
    out: list[Turn] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            group = "正常" if d.get("kind") == "legit" else d.get("group") or PLAN_GROUP.get(d.get("plan", ""), "其他")
            ts = d["turns"]
            for i, t in enumerate(ts):
                if t["sp"] != "C" or not t["text"].strip():
                    continue
                prev = next((x["text"] for x in reversed(ts[:i]) if x["sp"] == "T"), "")
                nxt = next((x for x in ts[i + 1 :] if x["sp"] == "T"), None)
                out.append(
                    Turn(
                        id=f"{d['id']}#{t['turn_id']}",
                        dialogue_id=d["id"],
                        family=d.get("card_id") or d.get("plan") or d["id"],
                        source=src,
                        split=d.get("split", ""),
                        scam_group=group,
                        title=d.get("title") or d.get("persona", ""),
                        turn_no=i,
                        teller_q=prev,
                        customer=t["text"],
                        codes=list(t.get("codes") or []),
                        next_q=nxt["text"] if nxt else "",
                        next_did=list(nxt.get("teller_did") or []) if nxt else [],
                        outcome=d.get("final_decision") or "",
                    )
                )
    return out


def ingest(db_url: str, embed_url: str, turns: list[Turn]) -> int:
    import psycopg

    model, vecs = Embedder(embed_url).embed([t.text for t in turns], batch=64)
    with psycopg.connect(db_url) as conn, conn.transaction():
        conn.execute("delete from conv_turns where source = any(%s)", (list({t.source for t in turns}),))
        with conn.cursor() as cur:
            cur.executemany(
                """insert into conv_turns (id, dialogue_id, family, source, split, scam_group, title, turn_no, teller_q, customer,
                                           codes, next_q, next_did, outcome, embedding, model)
                   values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::vector,%s)""",
                [
                    (
                        t.id,
                        t.dialogue_id,
                        t.family,
                        t.source,
                        t.split,
                        t.scam_group,
                        t.title,
                        t.turn_no,
                        t.teller_q,
                        t.customer,
                        t.codes,
                        t.next_q,
                        t.next_did,
                        t.outcome,
                        _vec(v),
                        model,
                    )
                    for t, v in zip(turns, vecs, strict=True)
                ],
            )
    return len(turns)


class ConvIndex:
    def __init__(
        self, turns: list[Turn], db_url: str = "", embedder: Embedder | None = None, k1: float = 1.2, b: float = 0.75
    ) -> None:
        self.turns, self.db_url, self.embedder = turns, db_url, embedder
        self.by_id = {t.id: i for i, t in enumerate(turns)}
        self.k1, self.b = k1, b
        self.tf = [Counter(tokens(t.text)) for t in turns]
        self.len = [sum(c.values()) for c in self.tf]
        self.avg = sum(self.len) / max(1, len(self.len))
        df: Counter = Counter()
        for c in self.tf:
            df.update(c.keys())
        n = len(turns)
        self.idf = {w: math.log(1 + (n - f + 0.5) / (f + 0.5)) for w, f in df.items()}
        self.last_mode = "bm25"

    @classmethod
    def from_db(cls, db_url: str, embed_url: str) -> ConvIndex | None:
        import psycopg
        from psycopg.rows import dict_row

        try:
            with psycopg.connect(db_url, row_factory=dict_row, connect_timeout=3) as conn:
                rows = conn.execute(
                    """select id, dialogue_id, family, source, split, scam_group, title, turn_no, teller_q, customer, codes,
                              next_q, next_did, outcome from conv_turns order by id"""
                ).fetchall()
        except Exception as e:  # noqa: BLE001
            log.warning("conv_rag: cannot read conv_turns: %s", e)
            return None
        turns = [Turn(**{**r, "codes": list(r["codes"]), "next_did": list(r["next_did"])}) for r in rows]
        return cls(turns, db_url, Embedder(embed_url) if embed_url else None) if turns else None

    # ---- 三個排名
    def _bm25(self, q: list[str]) -> dict[int, float]:
        out: dict[int, float] = {}
        qs = set(q)
        for i, tf in enumerate(self.tf):
            s = 0.0
            for w in qs:
                f = tf.get(w)
                if f:
                    s += (
                        self.idf[w] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.len[i] / self.avg))
                    )
            if s > 0:
                out[i] = s
        return out

    @lru_cache(maxsize=512)  # noqa: B019
    def _qvec(self, text: str) -> tuple[float, ...] | None:
        if not self.embedder:
            return None
        try:
            return tuple(self.embedder.one(text))
        except Exception as e:  # noqa: BLE001
            log.info("conv_rag: embed unavailable (%s), BM25 only", e)
            return None

    def _dense(self, text: str, limit: int = 60) -> dict[int, float]:
        """{turn index: cosine}；評測時可換成記憶體版本。"""
        v = self._qvec(text)
        if v is None:
            return {}
        import psycopg

        try:
            with psycopg.connect(self.db_url, connect_timeout=2) as conn:
                conn.execute("set hnsw.ef_search = 100")
                rows = conn.execute(
                    "select id, 1 - (embedding <=> %s::vector) from conv_turns order by embedding <=> %s::vector limit %s",
                    (_vec(v), _vec(v), limit),
                ).fetchall()
        except Exception as e:  # noqa: BLE001
            log.info("conv_rag: vector query failed (%s)", e)
            return {}
        return {self.by_id[i]: float(c) for i, c in rows if i in self.by_id}

    def _codes(self, codes: Sequence[str]) -> dict[int, float]:
        cs = set(codes)
        if not cs:
            return {}
        out = {}
        for i, t in enumerate(self.turns):
            hit = len(cs & set(t.codes))
            if hit:
                out[i] = hit + hit / len(cs | set(t.codes))  # 重疊數，再用 Jaccard 分高下
        return out

    # ---- 融合
    def search(
        self,
        teller_q: str,
        customer: str,
        codes: Sequence[str] = (),
        k: int = 3,
        mode: str = "wrrf",
        min_cos: float | None = MIN_COS,
        allow=None,
    ) -> list[dict]:
        """mode：bm25／dense／rrf（等權）／wrrf（加權，正式用）。allow(turn) 可過濾候選（評測用）。"""
        if is_backchannel(customer):
            return []
        text = context_text(teller_q, customer)
        ranks: dict[str, dict[int, float]] = {}
        dense = self._dense(text) if mode != "bm25" else {}
        if mode in ("bm25", "rrf", "wrrf"):
            ranks["bm25"] = self._bm25(tokens(text))
        if dense:
            ranks["dense"] = dense
        if mode in ("rrf", "wrrf"):
            ranks["codes"] = self._codes(codes)
        self.last_mode = "hybrid" if dense else "bm25"
        fused: dict[int, float] = {}
        for name, scores in ranks.items():
            w = 1.0 if mode != "wrrf" else WEIGHTS[name]
            order = [i for i in sorted(scores, key=lambda i: -scores[i]) if allow is None or allow(self.turns[i])]
            for r, i in enumerate(order[:100]):
                fused[i] = fused.get(i, 0.0) + w / (RRF_K + r)
        out, seen = [], set()
        for i in sorted(fused, key=lambda i: -fused[i]):
            t = self.turns[i]
            if t.family in seen:
                continue
            cos = dense.get(i)
            if min_cos is not None and dense and (cos is None or cos < min_cos):
                continue  # 有向量時才用門檻；向量服務不在時退回 BM25，不設門檻
            seen.add(t.family)
            out.append(
                {
                    "id": t.id,
                    "group": t.scam_group,
                    "title": t.title,
                    "teller_q": t.teller_q,
                    "customer": t.customer,
                    "codes": t.codes,
                    "next_q": t.next_q,
                    "outcome": t.outcome,
                    "cos": round(cos, 3) if cos is not None else None,
                    "score": round(fused[i], 5),
                }
            )
            if len(out) >= k:
                break
        return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m raozha_agent.conv_rag")
    ap.add_argument(
        "--db",
        default=os.environ.get(
            "RAOZHA_AGENT_RAG_DB_URL", link("rag_database", "postgresql://raozha:raozha-dev@localhost:5432/raozha")
        ),
    )
    ap.add_argument("--embed", default=os.environ.get("RAOZHA_AGENT_EMBED_URL", link("embed", "http://localhost:8102")))
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("ingest")
    a.add_argument("paths", nargs="+")
    s = sub.add_parser("search")
    s.add_argument("customer")
    s.add_argument("codes", nargs="*")
    s.add_argument("--teller", default="")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    if args.cmd == "ingest":
        turns = [t for p in args.paths for t in read_dialogues(p)]
        print(f"ingest {len(turns)} turns …")
        print("done:", ingest(args.db, args.embed, turns))
        return 0
    ix = ConvIndex.from_db(args.db, args.embed)
    if not ix:
        print("conv_turns 是空的：先 ingest")
        return 1
    for h in ix.search(args.teller, args.customer, args.codes, k=5):
        print(f"{h['cos']}  [{h['group']}] 客戶：{h['customer']}  → 行員接著：{h['next_q']}  （{h['outcome']}）")
    print("mode:", ix.last_mode)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
