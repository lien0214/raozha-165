"""資料集去重：找出太相似的對話（只比客戶說的話；行員是固定句型，不比）。

方法：中文字 3-gram 的 TF-IDF 向量，算兩兩 cosine（不需要額外套件）。
輸出：相似度分布、超過門檻的配對、同一個來源（情境卡／正常情境）被用了幾次；--write 會產生去重後的檔案。

Usage：python3 eval/agent/dedup.py data/agent-eval/dataset.v1.jsonl [--threshold 0.6] [--write data/agent-eval/dataset.v1.dedup.jsonl]
"""

from __future__ import annotations

import argparse
import json
import math
import re
from collections import Counter, defaultdict

CJK = re.compile(r"[一-鿿A-Za-z0-9]+")


def grams(text: str, n: int = 3) -> Counter:
    s = "".join(CJK.findall(text))
    return Counter(s[i : i + n] for i in range(max(0, len(s) - n + 1)))


def vectors(docs: list[str]):
    tfs = [grams(d) for d in docs]
    df = Counter(g for tf in tfs for g in tf)
    n = len(docs)
    vecs = []
    for tf in tfs:
        v = {g: c * math.log((1 + n) / (1 + df[g])) for g, c in tf.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        vecs.append({g: x / norm for g, x in v.items()})
    return vecs


def cos(a: dict, b: dict) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(x * b.get(g, 0.0) for g, x in a.items())


def source_of(d: dict) -> str:
    return d.get("card_id") or d.get("plan") or d["id"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--threshold", type=float, default=0.6)
    ap.add_argument("--write")
    a = ap.parse_args()
    ds = [json.loads(x) for x in open(a.path, encoding="utf-8")]
    texts = ["".join(t["text"] for t in d["turns"] if t["sp"] == "C") for d in ds]
    vecs = vectors(texts)
    n = len(ds)
    best = [0.0] * n
    pairs = []
    for i in range(n):
        for j in range(i + 1, n):
            s = cos(vecs[i], vecs[j])
            best[i], best[j] = max(best[i], s), max(best[j], s)
            if s >= a.threshold:
                pairs.append((s, i, j))
    buckets = Counter(min(9, int(b * 10)) for b in best)
    print(f"{n} 段；每段跟「最像的另一段」的相似度分布：")
    for k in range(10):
        print(f"  {k / 10:.1f}–{(k + 1) / 10:.1f}: {buckets.get(k, 0)}")
    reuse = Counter(source_of(d) for d in ds)
    print(f"來源重複使用：{sum(1 for c in reuse.values() if c > 1)} 個來源被用超過一次（最多 {max(reuse.values())} 次）")
    print(f"相似度 ≥ {a.threshold} 的配對：{len(pairs)}；其中同一來源 {sum(source_of(ds[i]) == source_of(ds[j]) for _, i, j in pairs)}")
    for s, i, j in sorted(pairs, reverse=True)[:8]:
        print(f"  {s:.2f} {ds[i]['id']} ↔ {ds[j]['id']}\n       「{texts[i][:50]}」\n       「{texts[j][:50]}」")
    if a.write:
        # 貪婪去重：依序保留，跟已保留的任何一段相似度 ≥ 門檻就丟掉
        keep: list[int] = []
        for i in range(n):
            if all(cos(vecs[i], vecs[k]) < a.threshold for k in keep):
                keep.append(i)
        with open(a.write, "w", encoding="utf-8") as f:
            for i in keep:
                f.write(json.dumps(ds[i], ensure_ascii=False) + "\n")
        kinds = Counter(ds[i]["kind"] for i in keep)
        print(f"去重後保留 {len(keep)} 段：{dict(kinds)} → {a.write}")
    by_kind = defaultdict(list)
    for d, b in zip(ds, best, strict=True):
        by_kind[d["kind"]].append(b)
    for k, v in by_kind.items():
        print(f"{k}：平均最大相似度 {sum(v) / len(v):.2f}")


if __name__ == "__main__":
    main()
