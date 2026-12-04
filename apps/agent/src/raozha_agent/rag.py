"""相似案例的 RAG 資料庫：Postgres＋pgvector 存案例、分段與向量；檢索 = 向量＋BM25（RRF 融合）＋話術特徵加權。

設計見 docs/50-architecture/rag.md。資料表見 db/migrations/0005_case_docs.sql。

    # 匯入（本機）：需要資料庫與向量服務（apps/embed，經 tunnel 在 localhost:8102）
    python -m raozha_agent.rag ingest data/news/articles.jsonl            # 新聞＋165 官方
    python -m raozha_agent.rag ingest --fictional                         # 虛構示範案例
    python -m raozha_agent.rag search "檢察官要我把錢轉到監管帳戶" SAFE_ACCOUNT AUTHORITY_CLAIM

授權：kind = official（165、金管會）／news（新聞：客戶螢幕只給摘要＋出處）／fictional（可自由使用）。
新聞只匯入本機資料庫；雲端環境只匯入 fictional。向量一律在本地算，不送雲端服務。
向量服務連不上時，檢索自動退回 BM25（跟原本一樣），服務不中斷。
"""

from __future__ import annotations

import argparse
import logging
import os
import re
from collections.abc import Sequence
from functools import lru_cache

import httpx
from raozha_common.config import link

from .retrieval import FICTIONAL, CaseIndex, Doc, read_docs, tokens

log = logging.getLogger("raozha.rag")
RRF_K = 60  # Reciprocal Rank Fusion 的常數（常用值）
CHUNK_CHARS = 300


def kind_of(d: Doc) -> str:
    if d.source.startswith("虛構"):
        return "fictional"
    if d.source.startswith(("165", "金管會")):
        return "official"
    return "news"


def chunk(d: Doc, size: int = CHUNK_CHARS) -> list[str]:
    """第 0 段＝標題＋摘要（最像查詢的通常是這段）；其餘依段落合併到約 size 字。"""
    out = [f"{d.title}。{d.summary}".strip()]
    buf = ""
    for p in (x.strip() for x in d.text.split("\n")):
        if not p:
            continue
        if buf and len(buf) + len(p) > size:
            out.append(buf)
            buf = ""
        buf = f"{buf}{p}" if not buf else f"{buf}\n{p}"
        while len(buf) > size * 1.5:  # 單一段落太長：硬切
            out.append(buf[:size])
            buf = buf[size:]
    if buf:
        out.append(buf)
    return out


class Embedder:
    """apps/embed 的用戶端。"""

    def __init__(self, url: str, timeout_s: float = 2.0) -> None:
        self.url, self.timeout_s = url.rstrip("/"), timeout_s

    def embed(self, texts: Sequence[str], batch: int = 32) -> tuple[str, list[list[float]]]:
        model, out = "", []
        for i in range(0, len(texts), batch):
            r = httpx.post(
                f"{self.url}/embed", json={"texts": list(texts[i : i + batch])}, timeout=max(self.timeout_s, 30)
            )
            r.raise_for_status()
            d = r.json()
            model = d["model"]
            out += d["vectors"]
        return model, out

    def one(self, text: str) -> list[float]:
        r = httpx.post(f"{self.url}/embed", json={"texts": [text]}, timeout=self.timeout_s)
        r.raise_for_status()
        return r.json()["vectors"][0]


def _vec(v: Sequence[float]) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in v) + "]"


# ------------------------------------------------------------------ 匯入


def ingest(db_url: str, embed_url: str, docs: list[Doc]) -> int:
    import psycopg

    emb = Embedder(embed_url)
    n = 0
    with psycopg.connect(db_url) as conn:
        for d in docs:
            parts = chunk(d)
            model, vecs = emb.embed(parts)
            with conn.transaction():
                conn.execute(
                    """insert into case_docs (id, kind, source, url, title, published_at, summary, body, scam_types, patterns,
                                              counter_intercept, elder, redistribute, image)
                       values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                       on conflict (id) do update set kind=excluded.kind, source=excluded.source, url=excluded.url,
                         title=excluded.title, published_at=excluded.published_at, summary=excluded.summary, body=excluded.body,
                         scam_types=excluded.scam_types, patterns=excluded.patterns, counter_intercept=excluded.counter_intercept,
                         elder=excluded.elder, redistribute=excluded.redistribute, image=excluded.image, ingested_at=now()""",
                    (
                        d.id,
                        kind_of(d),
                        d.source,
                        d.url,
                        d.title,
                        d.date,
                        d.summary,
                        d.text,
                        d.scam_types,
                        d.patterns,
                        d.counter_intercept,
                        d.elder,
                        d.redistribute,
                        d.image,
                    ),
                )
                conn.execute("delete from case_chunks where doc_id = %s", (d.id,))
                with conn.cursor() as cur:
                    cur.executemany(
                        "insert into case_chunks (doc_id, n, text, embedding, model) values (%s,%s,%s,%s::vector,%s)",
                        [(d.id, i, t, _vec(v), model) for i, (t, v) in enumerate(zip(parts, vecs, strict=True))],
                    )
            n += 1
    return n


# ------------------------------------------------------------------ 檢索


class RagIndex(CaseIndex):
    """CaseIndex（BM25＋話術特徵）＋ pgvector 向量檢索，兩種排名用 RRF 融合。"""

    def __init__(self, docs: list[Doc], db_url: str, embedder: Embedder | None) -> None:
        super().__init__(docs)
        self.db_url, self.embedder = db_url, embedder
        self.last_mode = "bm25"

    @classmethod
    def from_db(
        cls, db_url: str, embed_url: str, kinds: Sequence[str] = ("official", "news", "fictional")
    ) -> RagIndex | None:
        import psycopg
        from psycopg.rows import dict_row

        try:
            with psycopg.connect(db_url, row_factory=dict_row, connect_timeout=3) as conn:
                rows = conn.execute(
                    "select * from case_docs where kind = any(%s) order by id", (list(kinds),)
                ).fetchall()
        except Exception as e:  # noqa: BLE001 — 沒有資料表或連不上：交給呼叫端退回 jsonl
            log.warning("rag: cannot read case_docs: %s", e)
            return None
        docs = [
            Doc(
                id=r["id"],
                title=r["title"],
                source=r["source"],
                date=r["published_at"],
                url=r["url"],
                summary=r["summary"],
                text=r["body"],
                patterns=list(r["patterns"]),
                scam_types=list(r["scam_types"]) or ["其他"],
                counter_intercept=r["counter_intercept"],
                elder=r["elder"],
                redistribute=r["redistribute"],
                image=r["image"],
            )
            for r in rows
        ]
        return cls(docs, db_url, Embedder(embed_url) if embed_url else None) if docs else None

    @lru_cache(maxsize=256)  # noqa: B019
    def _query_vec(self, query: str) -> tuple[float, ...] | None:
        if not self.embedder or not query.strip():
            return None
        try:
            return tuple(self.embedder.one(query))
        except Exception as e:  # noqa: BLE001 — 向量服務不在：退回 BM25
            log.info("rag: embed unavailable (%s), using BM25 only", e)
            return None

    def _vector_ranks(self, query: str, limit: int = 40) -> dict[str, int]:
        v = self._query_vec(query)
        if v is None:
            return {}
        import psycopg

        try:
            with psycopg.connect(self.db_url, connect_timeout=2) as conn:
                rows = conn.execute(
                    """select doc_id, min(embedding <=> %s::vector) as d from case_chunks
                       where doc_id = any(%s) group by doc_id order by d limit %s""",
                    (_vec(v), [d.id for d in self.docs], limit),
                ).fetchall()
        except Exception as e:  # noqa: BLE001
            log.info("rag: vector query failed (%s), using BM25 only", e)
            return {}
        return {doc_id: r for r, (doc_id, _) in enumerate(rows)}

    def _base(self, query: str, q: list[str]) -> list[float]:
        bm = [self._bm25(q, i) for i in range(len(self.docs))]
        vr = self._vector_ranks(re.sub(r"\s+", " ", query)[:500])
        if not vr:
            self.last_mode = "bm25"
            return super()._base(query, q)
        self.last_mode = "hybrid"
        order = sorted(range(len(bm)), key=lambda i: -bm[i])
        br = {i: r for r, i in enumerate(order) if bm[i] > 0}
        fused = [
            (1 / (RRF_K + br[i]) if i in br else 0.0) + (1 / (RRF_K + vr[d.id]) if d.id in vr else 0.0)
            for i, d in enumerate(self.docs)
        ]
        top = max(fused, default=0) or 1.0
        return [x / top for x in fused]


def load_index(db_url: str, embed_url: str, news_path: str, kinds: Sequence[str]) -> CaseIndex | None:
    """優先用 RAG 資料庫；沒有資料就退回原本的 jsonl＋BM25。"""
    if db_url:
        ix = RagIndex.from_db(db_url, embed_url, kinds)
        if ix:
            return ix
    return CaseIndex.load(news_path)


# ------------------------------------------------------------------ 指令列


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m raozha_agent.rag")
    ap.add_argument(
        "--db",
        default=os.environ.get(
            "RAOZHA_AGENT_RAG_DB_URL", link("rag_database", "postgresql://raozha:raozha-dev@localhost:5432/raozha")
        ),
    )
    ap.add_argument("--embed", default=os.environ.get("RAOZHA_AGENT_EMBED_URL", link("embed", "http://localhost:8102")))
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("ingest", help="匯入語料（jsonl）到 RAG 資料庫")
    a.add_argument("path", nargs="?", default="")
    a.add_argument("--fictional", action="store_true", help="匯入內建的虛構示範案例")
    a.add_argument("--kinds", default="official,news,fictional", help="只匯入這些種類（雲端環境用 fictional）")
    s = sub.add_parser("search", help="試查")
    s.add_argument("query")
    s.add_argument("patterns", nargs="*")
    s.add_argument("--kinds", default="official,news,fictional")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    if args.cmd == "ingest":
        docs = read_docs(FICTIONAL if args.fictional else args.path)
        keep = set(args.kinds.split(","))
        docs = [d for d in docs if kind_of(d) in keep]
        print(f"ingest {len(docs)} docs …")
        print(f"done: {ingest(args.db, args.embed, docs)} docs")
        return 0
    ix = RagIndex.from_db(args.db, args.embed, args.kinds.split(","))
    if not ix:
        print("RAG 資料庫是空的：先 ingest")
        return 1
    for r in ix.search(args.query, args.patterns, k=5):
        print(f"{r['score']:.3f}  [{r['type']}] {r['title']}  ← {r['src']}  hit={r['hit']}")
    print("mode:", ix.last_mode, "| query tokens:", len(tokens(args.query)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
