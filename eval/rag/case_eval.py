"""相似案例 RAG 的評測（行員畫面右側「案例庫比對」）：300 段對話，比較 BM25／向量／混合。

設定（報告：eval/rag/case_eval.md）
- 語料：本機 RAG 資料庫 case_docs 全部 467 篇（official 287、news 134、fictional 46）。
- 查詢：300 段對話 = dataset.v2 詐騙 162 段 + dialogues.jsonl 詐騙 54 段 + dataset.v2 正常 84 段（seed 42 抽樣）。
  查詢文字照正式程式（session.matches）：客戶說過的話用「。」接起來，取最後 400 字。
- 話術特徵：兩種條件
  gold  = 對話標註的特徵（整段累積）——上限
  rules = 關鍵字規則（RuleAnalyzer）逐句偵測——不用 LLM 的實際下限
- 防洩漏：dataset.v2 是從 165 案例改寫的；語料裡跟查詢同一個網址的那篇案例排除，不能找到自己。
- 指標：詐騙對話看第一名／前三名的詐騙類型對不對（類型對照表見 TYPE_OK）；正常對話看「會不會跳出案例卡」。
  正式畫面要偵測到 ≥ 2 個對話特徵才會顯示案例卡（SHOW_MIN），兩種都報。

  cd apps/agent && uv run --no-sync --with 'psycopg[binary]' python ../../eval/rag/case_eval.py
"""

from __future__ import annotations

import json
import os
import random
import sys
from collections import Counter
from pathlib import Path

from raozha_agent.rag import RRF_K, RagIndex
from raozha_agent.retrieval import CaseIndex
from raozha_agent.rules import RuleAnalyzer
from raozha_common.catalog import PATTERNS
from raozha_common.observation import Turn, TurnContext

ROOT = Path(__file__).resolve().parents[2]
DB = os.environ.get("RAOZHA_AGENT_RAG_DB_URL", "postgresql://raozha:raozha-dev@localhost:5432/raozha")
EMBED = os.environ.get("RAOZHA_AGENT_EMBED_URL", "http://localhost:8102")
SEED, N_LEGIT, K, SHOW_MIN = 42, 84, 3, 2
CONV = {c for c, p in PATTERNS.items() if p.source in ("對話", "行員觀察")}

# 查詢的詐騙類別 → 語料裡算「對」的類型（兩邊的分類名稱不同，人工對照）
TYPE_OK = {
    "假冒檢警": {"假冒檢警", "假冒機關"},
    "假交友": {"假交友"},
    "假交友-投資": {"假交友", "假投資"},
    "假買家": {"假網拍", "假網購"},
    "假冒親友": {"假冒親友", "假親友借錢"},
    "假投資": {"假投資"},
    "假冒銀行電信客服": {"假冒銀行", "解除分期"},
    "騙取人頭帳戶": {"假求職", "假貸款"},
    "解除分期": {"解除分期", "假網拍", "假網購"},
    "盜用帳號": {"假冒親友", "假親友借錢"},
}
PLAN = {"fake_police_transfer": "假冒檢警", "fake_police_cash": "假冒檢警", "invest_downpayment": "假投資",
        "invest_renovation": "假投資", "invest_nephew": "假投資", "invest_overseas": "假投資",
        "fake_relative": "假冒親友", "installment_cancel": "解除分期", "romance_online": "假交友"}


def queries() -> list[dict]:
    v2 = [json.loads(x) for x in open(ROOT / "data/agent-eval/dataset.v2.jsonl", encoding="utf-8")]
    dl = [json.loads(x) for x in open(ROOT / "data/agent-eval/dialogues.jsonl", encoding="utf-8")]
    out = []
    for d in v2:
        if d["kind"] == "scam":
            g = "假交友-投資" if d["scam_type"] == "假交友-投資" else d["group"]
            out.append(dict(id=d["id"], src="dataset.v2", gold=g, url=d.get("url", ""), turns=d["turns"]))
    for d in dl:
        if d["kind"] == "scam":
            out.append(dict(id=d["id"], src="dialogues", gold=PLAN[d["plan"]], url="", turns=d["turns"]))
    legit = [d for d in v2 if d["kind"] == "legit"]
    for d in random.Random(SEED).sample(legit, N_LEGIT):
        out.append(dict(id=d["id"], src="dataset.v2", gold=None, url="", turns=d["turns"]))
    return out


RULES = RuleAnalyzer()


def patterns(q: dict, how: str) -> list[str]:
    cs: list[str] = []
    ts = q["turns"]
    for i, t in enumerate(ts):
        if t["sp"] != "C":
            continue
        if how == "gold":
            new = t.get("codes") or []
        else:
            recent = [Turn(turn_id=x["turn_id"], sp=x["sp"], text=x["text"]) for x in ts[max(0, i - 6) : i] if x["sp"] in "TC"]
            obs = RULES.analyze(TurnContext(turn=Turn(turn_id=t["turn_id"], sp="C", text=t["text"]), recent=recent, phase="sop"))
            new = obs.codes()
        cs += [c for c in new if c not in cs and c in PATTERNS]
    return cs


class VectorOnly(RagIndex):
    """只用向量排名（RRF 的向量那一半），話術特徵加權照舊。"""

    def _base(self, query, q):
        vr = self._vector_ranks(query[:500])
        raw = [1 / (RRF_K + vr[d.id]) if d.id in vr else 0.0 for d in self.docs]
        top = max(raw, default=0) or 1.0
        return [x / top for x in raw]


def main() -> None:
    hyb = RagIndex.from_db(DB, EMBED, ["official", "news", "fictional"])
    vec = VectorOnly(hyb.docs, DB, hyb.embedder)
    bm = CaseIndex(hyb.docs)
    url_of = {d.id: d.url for d in hyb.docs}
    type_of = {d.id: d.scam_types for d in hyb.docs}
    qs = queries()
    print(f"corpus {len(hyb.docs)} docs; queries {len(qs)}: {Counter(q['gold'] or '正常' for q in qs).most_common()}")
    rows = []
    for how in ("gold", "rules"):
        for name, ix in (("BM25", bm), ("向量", vec), ("混合", hyb)):
            sc = Counter()
            for q in qs:
                cs = patterns(q, how)
                text = "。".join(t["text"] for t in q["turns"] if t["sp"] == "C")[-400:]
                hits = [h for h in ix.search(text, cs, k=K + 3) if not (q["url"] and url_of[h["id"]] == q["url"])][:K]
                shown = len([c for c in cs if c in CONV]) >= SHOW_MIN and bool(hits)
                if q["gold"] is None:
                    sc["legit"] += 1
                    sc["legit_shown"] += shown
                    continue
                ok = TYPE_OK[q["gold"]]
                good = [bool(set(type_of[h["id"]]) & ok) for h in hits]
                sc["scam"] += 1
                sc["top1"] += bool(good[:1] and good[0])
                sc["top3"] += any(good)
                sc["shown"] += shown
                sc["shown_top1"] += shown and bool(good[:1] and good[0])
                sc["empty"] += not hits
            rows.append((how, name, sc))
            n, m = sc["scam"], sc["legit"]
            print(f"{how:5} {name:4} 第一名對 {sc['top1'] / n:6.1%}  前三名有對 {sc['top3'] / n:6.1%}  "
                  f"顯示卡片 {sc['shown'] / n:6.1%}  顯示且第一名對 {sc['shown_top1'] / n:6.1%}  沒結果 {sc['empty']}  "
                  f"| 正常對話跳出卡片 {sc['legit_shown'] / m:6.1%} (n={n}/{m})", flush=True)
    json.dump([(a, b, dict(c)) for a, b, c in rows], open(ROOT / "eval/rag/case_eval.json", "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    sys.exit(main())
