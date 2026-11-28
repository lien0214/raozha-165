"""依劇本（plans.py）產生評測對話：客戶的話由 LLM 寫，標準答案來自劇本。

輸出：data/agent-eval/dialogues.jsonl（不進 git）。每個（劇本 × 風格 × 版本）一段對話。
版本 0 = dev（調 prompt 用），版本 1 = test（只拿來報告，不看錯誤細節，避免過度擬合）。

⚠️ 生成用的 LLM 跟被評測的 LLM 若是同一個模型，結果會偏樂觀（自己出題自己答）；
   報告時要標明，並用 gold/（人工撰寫）交叉檢查。

Usage（repo 根目錄，需要 ssh -L 8200 到 ryan5080 的 vLLM）：
  cd apps/agent && uv run python ../../eval/agent/gen_dialogues.py --out ../../data/agent-eval/dialogues.jsonl
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from plans import PLANS, STYLES  # noqa: E402
from raozha_agent.providers import OpenAICompatible  # noqa: E402
from raozha_common.catalog import CONVERSATION_CODES, PATTERNS  # noqa: E402

SYSTEM = (
    "你在幫銀行製作「臨櫃防詐關懷提問」的訓練用模擬對話。請扮演一位台灣的長輩客戶，"
    "依照指定的意思說一句話。只輸出客戶說的那一句話本身，不要加引號、說明或旁白。"
)


def prompt(plan, beat, history, style, persona):
    others = [c for c in CONVERSATION_CODES if c not in beat.codes]
    avoid = "、".join(PATTERNS[c].label for c in others)
    must = "、".join(PATTERNS[c].label for c in beat.codes) or "（沒有特別的警訊）"
    hist = "\n".join(f"{'行員' if sp == 'T' else '客戶'}：{t}" for sp, t in history[-6:]) or "（剛開始）"
    return (
        f"【客戶】{persona}\n【背景】{plan.summary}\n【說話風格】{STYLES[style]}\n"
        f"【前面的對話】\n{hist}\n"
        f"【這一句要表達的意思】{beat.say}\n"
        f"【這一句一定要讓人聽得出來的訊號】{must}\n"
        f"【這一句不要提到】{avoid}（除非上面要求）。也不要說出「詐騙」「被騙」。\n"
        "長度 8 到 40 個字，一句話就好。"
    )


PERSONAS = [
    "78 歲的阿嬤，住台中",
    "82 歲的阿公，退休公務員",
    "71 歲的阿姨，住高雄",
    "85 歲的阿伯，台語比較流利",
    "69 歲的阿嬤，跟兒子同住",
]


async def gen_one(llm, plan, style, variant, sem):
    rng = random.Random(f"{plan.key}-{style}-{variant}")
    persona = rng.choice(PERSONAS)
    history, turns = [], []
    async with sem:
        for i, b in enumerate(plan.beats):
            if b.sp == "T":
                text = b.say
            else:
                text = ""
                for _ in range(3):
                    c = await llm.complete(SYSTEM, prompt(plan, b, history, style, persona), max_tokens=120)
                    text = c.text.strip().strip("「」\"' ").split("\n")[0]
                    if 4 <= len(text) <= 60 and "詐騙" not in text:
                        break
            history.append((b.sp, text))
            turns.append(
                {
                    "turn_id": f"u{i + 1}",
                    "sp": b.sp,
                    "text": text,
                    "codes": b.codes,
                    "purpose": b.purpose,
                    "relation": b.relation,
                    "decision": b.decision,
                    "denial": b.denial,
                    "teller_did": b.teller_did,
                    "intent": b.say if b.sp == "C" else None,
                }
            )
    return {
        "id": f"{plan.key}.{style}.v{variant}",
        "plan": plan.key,
        "kind": plan.kind,
        "style": style,
        "split": "dev" if variant == 0 else "test",
        "persona": persona,
        "should_propose": plan.should_propose,
        "harness_expect": plan.harness_expect,
        "final_decision": plan.final_decision,
        "turns": turns,
        "generator": llm.model,
    }


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--base-url", default="http://localhost:8200/v1")
    ap.add_argument("--model", default="qwen3-8b")
    ap.add_argument("--variants", type=int, default=2)
    a = ap.parse_args()
    llm = OpenAICompatible(
        a.base_url,
        a.model,
        extra_body={"chat_template_kwargs": {"enable_thinking": False}},
        temperature=0.9,
        timeout_s=60,
    )
    sem = asyncio.Semaphore(6)
    jobs = [gen_one(llm, p, s, v, sem) for p in PLANS for s in STYLES for v in range(a.variants)]
    out = await asyncio.gather(*jobs)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        for d in out:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    print(f"wrote {len(out)} dialogues to {a.out}")


if __name__ == "__main__":
    asyncio.run(main())
