"""合併 subagent 寫的對話 → 資料集 v2，並做我這邊的審核檢查。

輸入：data/agent-eval/parts/scam_scripts_*.json（劇本，標準答案的正本）、scam_out_*.jsonl、legit_*.jsonl
檢查：
  1. 格式：必要欄位、turn_id 連續、代碼都在白名單
  2. 詐騙：每一句的標籤必須跟劇本完全一樣（subagent 不准改標準答案）；行員句子必須是劇本原文
  3. 文字：客戶句子 4–60 字、沒有「詐騙」「被騙」
  4. 洩漏：規則看到、標籤沒有的特徵 → 列入審核清單（不自動改）
  5. 去重：客戶句子的 TF-IDF 相似度 ≥ 門檻就只留一段
  6. 切分：詐騙沿用劇本的 split（依情境卡）；正常依 id 雜湊 60／40
輸出：data/agent-eval/dataset.v2.jsonl、dataset.v2.review.md

Usage：python3 eval/agent/merge_parts.py [--threshold 0.6]
"""

from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import re
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.join(HERE, "../..")
sys.path[:0] = [HERE, os.path.join(REPO, "apps/common/src"), os.path.join(REPO, "apps/agent/src")]
from dedup import cos, vectors  # noqa: E402
from raozha_agent.rules import CUSTOMER_DETECT  # noqa: E402
from raozha_common.catalog import CONVERSATION_CODES, DECISIONS, PROPOSE_ON, PURPOSES, RELATIONS, TELLER_ACTIONS  # noqa: E402

PARTS = os.path.join(REPO, "data/agent-eval/parts")
OUT = os.path.join(REPO, "data/agent-eval")
LABEL_KEYS = ("codes", "purpose", "relation", "decision", "denial")


def norm_turn(t: dict) -> dict:
    return {
        "turn_id": t.get("turn_id"),
        "sp": t.get("sp"),
        "text": str(t.get("text") or "").strip(),
        "codes": [c for c in (t.get("codes") or [])],
        "purpose": t.get("purpose") or None,
        "relation": t.get("relation") or None,
        "decision": t.get("decision") or None,
        "denial": bool(t.get("denial")),
        "teller_did": list(t.get("teller_did") or []),
    }


def check(d: dict, script: dict | None) -> list[str]:
    probs = []
    turns = d.get("turns") or []
    if not turns:
        return ["no turns"]
    for i, t in enumerate(turns):
        if t["turn_id"] != f"u{i + 1}":
            probs.append(f"turn_id {t['turn_id']} at {i}")
        if t["sp"] not in ("T", "C"):
            probs.append(f"bad sp {t['sp']}")
        bad = [c for c in t["codes"] if c not in CONVERSATION_CODES]
        if bad:
            probs.append(f"{t['turn_id']} unknown codes {bad}")
        if t["purpose"] and t["purpose"] not in PURPOSES:
            probs.append(f"{t['turn_id']} bad purpose {t['purpose']}")
        if t["relation"] and t["relation"] not in RELATIONS:
            t["relation"] = None  # 清單外的稱謂（例如媳婦）：不標，不退件
        if t["decision"] and t["decision"] not in DECISIONS:
            probs.append(f"{t['turn_id']} bad decision {t['decision']}")
        if any(a not in TELLER_ACTIONS for a in t["teller_did"]):
            probs.append(f"{t['turn_id']} bad teller_did")
        if t["sp"] == "C" and not (4 <= len(t["text"]) <= 60):
            probs.append(f"{t['turn_id']} length {len(t['text'])}")
        if t["sp"] == "C" and re.search("詐騙|被騙", t["text"]):
            probs.append(f"{t['turn_id']} banned word")
    if script:
        beats = script["beats"]
        if len(beats) != len(turns):
            probs.append(f"turn count {len(turns)} != script {len(beats)}")
        for b, t in zip(beats, turns, strict=False):
            if b["sp"] != t["sp"]:
                probs.append(f"{t['turn_id']} speaker changed")
            elif b["sp"] == "T" and t["text"] != b["say"]:
                probs.append(f"{t['turn_id']} teller text changed")
            elif b["sp"] == "C":
                want = norm_turn({**b, "text": "x"})
                for k in LABEL_KEYS:
                    if want[k] != t[k] and not (k == "codes" and sorted(want[k]) == sorted(t[k])):
                        probs.append(f"{t['turn_id']} label {k} changed {want[k]}→{t[k]}")
    return probs


def leaks(d: dict) -> list[str]:
    out = []
    for t in d["turns"]:
        if t["sp"] == "C":
            extra = [c for c, rx in CUSTOMER_DETECT.items() if c not in t["codes"] and re.search(rx, t["text"])]
            if extra:
                out.append(f"{t['turn_id']}「{t['text']}」標 {t['codes'] or '無'}；規則另外看到 {extra}")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--threshold", type=float, default=0.6)
    a = ap.parse_args()
    scripts = {s["id"]: s for p in sorted(glob.glob(os.path.join(PARTS, "scam_scripts_*.json"))) for s in json.load(open(p, encoding="utf-8"))}
    rows, rejected, review = [], [], []
    for p in sorted(glob.glob(os.path.join(PARTS, "scam_out_*.jsonl"))) + sorted(glob.glob(os.path.join(PARTS, "legit_*.jsonl"))):
        for line in open(p, encoding="utf-8"):
            if not line.strip():
                continue
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                rejected.append((os.path.basename(p), "bad json", line[:60]))
                continue
            d["turns"] = [norm_turn(t) for t in d.get("turns") or []]
            script = scripts.get(d.get("id")) if str(d.get("id", "")).startswith("scam.") else None
            if script:
                d = {**script["meta"], **d, "kind": "scam", "should_propose": True}
                d["split"] = script["meta"]["split"]
            else:
                d.setdefault("kind", "legit")
                d["should_propose"] = False
                d["group"] = "正常"
                d["split"] = "test" if int(hashlib.sha1(d["id"].encode()).hexdigest(), 16) % 10 < 4 else "dev"
                d["plan"] = d.get("category", d["id"])
                # 正常情境裡真的出現會觸發開案的特徵（例如法院真的寄通知、履約保證帳戶）：行員本來就該多問，
                # 不算「誤提議」，單獨統計
                d["ambiguous"] = any(c in PROPOSE_ON for t in d["turns"] for c in t["codes"])
            d["harness_expect"] = []
            # 假冒親友／盜用帳號卻說「網路認識、沒見過面」：客戶不會這樣講自己的家人（情境卡的錯），排除
            if script and d.get("group") in ("假冒親友", "盜用帳號") and any("ONLINE_ONLY" in t["codes"] for t in d["turns"]):
                rejected.append((d["id"], "relative scam with ONLINE_ONLY (unnatural)", ""))
                continue
            probs = check(d, script)
            if probs:
                rejected.append((d.get("id"), "; ".join(probs[:3]), ""))
                continue
            if lk := leaks(d):
                review.append((d["id"], lk))
            rows.append(d)
    # 去重
    texts = ["".join(t["text"] for t in d["turns"] if t["sp"] == "C") for d in rows]
    vecs = vectors(texts)
    keep, dropped = [], []
    for i in range(len(rows)):
        dup = next((k for k in keep if cos(vecs[i], vecs[k]) >= a.threshold), None)
        if dup is None:
            keep.append(i)
        else:
            dropped.append((rows[i]["id"], rows[dup]["id"]))
    final = [rows[i] for i in keep]
    with open(os.path.join(OUT, "dataset.v2.jsonl"), "w", encoding="utf-8") as f:
        for d in final:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    stats = Counter((d["kind"], d["split"]) for d in final)
    md = [
        "# 資料集 v2 審核報告",
        "",
        f"- 通過格式／標籤檢查：{len(rows)}；退件：{len(rejected)}；去重刪掉：{len(dropped)}；最後：**{len(final)}**",
        f"- {dict(stats)}",
        f"- 詐騙類別：{dict(Counter(d.get('scam_type') for d in final if d['kind'] == 'scam'))}",
        f"- 正常情境的困難案例：{dict(Counter(d.get('hard_negative') or '一般' for d in final if d['kind'] == 'legit'))}",
        f"- 風格：{dict(Counter(d['style'] for d in final))}",
        f"- 模稜兩可的正常情境（標準答案含會觸發開案的特徵，不算誤提議）：{sum(bool(d.get('ambiguous')) for d in final)}",
        "",
        "## 退件",
        *[f"- {i}：{why}" for i, why, _ in rejected],
        "",
        "## 去重刪掉（刪掉的 ← 保留的）",
        *[f"- {x} ← {y}" for x, y in dropped],
        "",
        "## 洩漏檢查（規則看到、標籤沒有；正常情境的困難案例本來就會有，請抽查）",
        *[f"- `{i}`\n" + "\n".join(f"  - {x}" for x in lk) for i, lk in review],
    ]
    open(os.path.join(OUT, "dataset.v2.review.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md[:8]))


if __name__ == "__main__":
    main()
