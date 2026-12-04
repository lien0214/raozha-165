"""對話 RAG 的檢索評測：比較 bm25／dense／rrf／wrrf，並定 cosine 門檻。不呼叫付費 API（向量是 conv_turns 裡現成的）。

做法：dev 對話當資料庫、test 對話的每一句客戶的話當查詢；排除同一個案例（family，避免找到同一段的另一種說法）。
話術特徵用「這段對話到這句為止的標註」模擬 SOP 引擎（偏樂觀：真實引擎會漏標）。
指標：
  group@1  第一名跟查詢是同一類（假冒檢警／假交友／正常…）
  group@3  前 3 名裡同一類的比例
  code@3   前 3 名至少一筆跟這句的話術特徵有重疊（只算有標註的句子）

  cd apps/agent && uv run --no-sync --with 'psycopg[binary]' --with numpy python ../../eval/rag/conv_eval.py
"""

from __future__ import annotations

import os

import numpy as np
import psycopg
from raozha_agent.conv_rag import ConvIndex, Turn, is_backchannel

DB = os.environ.get(
    "RAOZHA_AGENT_RAG_DB_URL", "postgresql://raozha:raozha-dev@localhost:5432/raozha"
)

with psycopg.connect(DB) as conn:
    rows = conn.execute(
        """select id, dialogue_id, family, source, split, scam_group, title, turn_no, teller_q, customer, codes,
                  next_q, next_did, outcome, embedding::text from conv_turns order by id"""
    ).fetchall()
turns, vecs = [], []
for r in rows:
    turns.append(
        Turn(
            *r[:10],
            codes=list(r[10]),
            next_q=r[11],
            next_did=list(r[12]),
            outcome=r[13],
        )
    )
    vecs.append(
        np.array([float(x) for x in r[14].strip("[]").split(",")], dtype=np.float32)
    )
M = np.stack(vecs)
pos = {t.id: i for i, t in enumerate(turns)}


class MemIndex(ConvIndex):
    def __init__(self, turns):
        super().__init__(turns)
        self.q = None

    def _dense(self, text, limit=60):
        sims = M @ self.q
        top = np.argsort(-sims)[: limit * 4]
        return {int(i): float(sims[i]) for i in top}


ix = MemIndex(turns)
queries = [t for t in turns if t.split == "test" and not is_backchannel(t.customer)]
acc: dict[str, set] = {}
qcodes = {}
for t in sorted(turns, key=lambda t: (t.dialogue_id, t.turn_no)):
    s = acc.setdefault(t.dialogue_id, set())
    s |= set(t.codes)
    qcodes[t.id] = sorted(s)

import raozha_agent.conv_rag as C

print(
    f"index: {sum(t.split == 'dev' for t in turns)} dev turns | queries: {len(queries)} test turns"
)
print(
    "詐騙句：同類@1＝第一名是同一類詐騙；判對＝第一名的詐騙／正常判斷一致；特徵@1＝第一名跟這句的標註有重疊\n"
)
CONFIGS = [
    ("bm25", "bm25", None),
    ("dense", "dense", None),
    ("rrf 等權", "rrf", None),
    ("wrrf d1 b.5 c1", "wrrf", {"dense": 1, "bm25": 0.5, "codes": 1}),
    ("wrrf d1 b1 c.5", "wrrf", {"dense": 1, "bm25": 1, "codes": 0.5}),
]
tops = {}
for name, mode, w in CONFIGS:
    if w:
        C.WEIGHTS.update(w)
    r = {"scam": [0, 0, 0, 0], "legit": [0, 0]}
    for q in queries:
        ix.q = M[pos[q.id]]
        hs = ix.search(
            q.teller_q,
            q.customer,
            qcodes[q.id],
            k=3,
            mode=mode,
            min_cos=None,
            allow=lambda t, q=q: t.split == "dev" and t.family != q.family,
        )
        legit = q.scam_group == "正常"
        if legit:
            r["legit"][0] += 1
            r["legit"][1] += bool(hs) and hs[0]["group"] == "正常"
        else:
            s_ = r["scam"]
            s_[0] += 1
            if hs:
                s_[1] += hs[0]["group"] == q.scam_group
                s_[2] += hs[0]["group"] != "正常"
                s_[3] += bool(set(hs[0]["codes"]) & set(q.codes))
        if name.startswith("wrrf d1 b1") and hs:
            tops[q.id] = (hs[0]["cos"], (hs[0]["group"] == "正常") == legit)
    s_, l_ = r["scam"], r["legit"]
    print(
        f"{name:15} 詐騙句 同類@1 {s_[1] / s_[0]:6.1%}  判對 {s_[2] / s_[0]:6.1%}  特徵@1 {s_[3] / s_[0]:6.1%}"
        f" | 正常句 判對 {l_[1] / l_[0]:6.1%}  (n={s_[0]}/{l_[0]})"
    )

print("\nwrrf（d1 b1 c.5）第一名的 cosine 門檻：")
print(f"{'門檻':>5} {'顯示比例':>8} {'詐騙/正常判對':>12}")
for th in (0.5, 0.6, 0.7, 0.75, 0.8):
    shown = [ok for c, ok in tops.values() if c is not None and c >= th]
    print(
        f"{th:5.2f} {len(shown) / len(tops):8.1%} {sum(shown) / max(len(shown), 1):12.1%}"
    )
