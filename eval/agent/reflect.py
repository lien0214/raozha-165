"""反思：讀評測的錯誤，請 LLM 提出「特徵定義／例句／prompt 規則」的修改建議，寫成給人審核的報告。

這是 agent-design.md〈SOP 迭代迴圈〉的自動化部分——只提建議，不會改任何檔案。
人核准後手動修改 apps/common/.../catalog.py 或 SOP，再跑 run_eval.py 比較（dev 調參、test 只看總數、gold 不調參）。

Usage（apps/agent 環境，需要 ssh -L 8200）：
  cd apps/agent && uv run python ../../eval/agent/reflect.py --errors ../../data/agent-eval/results/dev-hybrid.json --out ../../data/agent-eval/reflect.md
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from collections import defaultdict

from raozha_agent.llm import parse_json
from raozha_agent.providers import OpenAICompatible
from raozha_common.catalog import PATTERNS, Catalog

SYSTEM = (
    "你是對話理解系統的評測分析師。系統用一份「話術特徵定義」讓 LLM 標註銀行臨櫃對話中客戶說的話。"
    "下面是某個特徵的誤報（FP：不該標卻標了）與漏報（FN：該標卻沒標）。請找出共同原因，"
    "提出最小、可泛化的定義修改。不要把錯誤句子原封不動抄成例句（會過度擬合），要改寫成意思相同、說法不同的句子。"
    '只輸出 JSON：{"cause": "共同原因", "definition": "建議的新定義（或 null 表示不用改）", '
    '"add_examples": ["新增的正例"], "add_not_examples": ["新增的反例"], "rule": "建議在 prompt 加的一條規則（或 null）", "risk": "這樣改可能造成的副作用"}'
)


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--errors", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--base-url", default="http://localhost:8200/v1")
    ap.add_argument("--model", default="qwen3-8b")
    ap.add_argument("--min", type=int, default=2, help="至少幾筆錯誤才分析")
    a = ap.parse_args()
    data = json.load(open(a.errors, encoding="utf-8"))
    groups: dict[str, list] = defaultdict(list)
    other: list = []
    for kind, did, code, text in data["errors"]:
        if kind in ("FP", "FN") and code in PATTERNS:
            groups[code].append((kind, text))
        else:
            other.append((kind, did, code, text))
    llm = OpenAICompatible(a.base_url, a.model, extra_body={"chat_template_kwargs": {"enable_thinking": False}}, timeout_s=90, temperature=0.2)
    defs = Catalog().conversation_definitions()
    lines = [
        "# 反思報告（待人審核）",
        "",
        f"來源：`{os.path.basename(a.errors)}`；模型：{a.model}。只提建議，不會改檔。",
        "",
        "| 特徵 | 誤報 | 漏報 |",
        "|---|---|---|",
    ]
    for code, errs in sorted(groups.items(), key=lambda x: -len(x[1])):
        lines.append(f"| {code}（{PATTERNS[code].label}） | {sum(k == 'FP' for k, _ in errs)} | {sum(k == 'FN' for k, _ in errs)} |")
    for code, errs in sorted(groups.items(), key=lambda x: -len(x[1])):
        if len(errs) < a.min:
            continue
        user = f"【所有特徵定義】\n{defs}\n\n【要分析的特徵】{code}（{PATTERNS[code].label}）\n【錯誤】\n" + "\n".join(f"- {k}：{t}" for k, t in errs[:20])
        c = await llm.complete(SYSTEM, user, max_tokens=700)
        try:
            r = parse_json(c.text)
        except (ValueError, json.JSONDecodeError):
            r = {"cause": c.text[:300]}
        lines += [f"\n## {code}（{PATTERNS[code].label}）", "", "錯誤：", *[f"- {k}：{t}" for k, t in errs[:10]], ""]
        for key, label in (("cause", "共同原因"), ("definition", "建議定義"), ("rule", "建議規則"), ("risk", "副作用")):
            if r.get(key):
                lines.append(f"- **{label}**：{r[key]}")
        for key, label in (("add_examples", "新增正例"), ("add_not_examples", "新增反例")):
            if r.get(key):
                lines.append(f"- **{label}**：" + "；".join(f"「{x}」" for x in r[key]))
    if other:
        lines += ["\n## 其他錯誤（決定、誤提議）", "", *[f"- {k} {d} {c} {t}" for k, d, c, t in other[:30]]]
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    open(a.out, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print(f"wrote {a.out}")


if __name__ == "__main__":
    asyncio.run(main())
