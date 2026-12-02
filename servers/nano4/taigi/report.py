"""把 results/<dir>/*.summary.json 整理成一張表（markdown）。用法：python taigi/report.py results/taigi"""

import glob
import json
import sys

d = sys.argv[1] if len(sys.argv) > 1 else "results/taigi"
rows = [json.load(open(f)) for f in sorted(glob.glob(f"{d}/*.summary.json"))]
print("| 模型 | 華→台漢字 chrF | 華→台羅 chrF（去聲調） | 台→華 chrF | 每題延遲 p50 | 失敗 |")
print("|---|---|---|---|---|---|")
for r in sorted(rows, key=lambda r: -((r.get("zh2han") or {}).get("chrF") or 0)):
    g = lambda k, f="chrF": (r.get(k) or {}).get(f)  # noqa: E731
    errs = sum((r.get(k) or {}).get("errors", 0) for k in ("zh2han", "zh2lo", "han2zh"))
    print(f"| {r['model']} | {g('zh2han')} | {g('zh2lo')}（{g('zh2lo', 'chrF_no_tone')}） | {g('han2zh')} | {g('zh2han', 'latency_p50_s')} s | {errs} |")
